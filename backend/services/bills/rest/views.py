import secrets
import string
import json
import os
from decimal import Decimal

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.conf import settings
from django.core.files.storage import FileSystemStorage
from django.db import IntegrityError, transaction, models
from django.shortcuts import get_object_or_404
from django.utils import timezone
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from services.bills.fuzzy import find_best_match
from services.bills.models import BillItem, Session, SessionMember, User, ItemClaim, ReceiptJob
from services.bills.queue import enqueue_receipt_job
from services.bills.rest.serializers import (
    BillItemCreateSerializer,
    BillItemSerializer,
    BillItemUpdateSerializer,
    ClaimByQueryRequestSerializer,
    ReceiptJobSerializer,
    ReceiptUploadSerializer,
    SessionCreateSerializer,
    SessionJoinSerializer,
    SessionMemberSerializer,
    SessionSerializer,
    ClaimItemRequestSerializer,
    ItemClaimSerializer,
)

_channel_layer = get_channel_layer()
_receipt_storage = FileSystemStorage(location=os.path.join(settings.MEDIA_ROOT, "receipts"))
RECEIPT_PROGRESS_TOTAL = 4


def _generate_invite_code(length: int = 8) -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def _create_unique_invite_code() -> str:
    for _ in range(10):
        invite_code = _generate_invite_code()
        if not Session.objects.filter(invite_code=invite_code).exists():
            return invite_code
    raise RuntimeError("Unable to generate unique invite code")


def _broadcast_item(invite_code: str, item) -> None:
    from services.bills.rest.serializers import BillItemSerializer
    payload = BillItemSerializer(item).data
    payload_json = json.loads(json.dumps(payload, default=str))

    async_to_sync(_channel_layer.group_send)(
        f"bill_{invite_code.upper()}",
        {
            "type": "item_updated",
            "item": payload_json,
        },
    )


def _broadcast_item_created(invite_code: str, item) -> None:
    from services.bills.rest.serializers import BillItemSerializer
    payload = BillItemSerializer(item).data
    payload_json = json.loads(json.dumps(payload, default=str))

    async_to_sync(_channel_layer.group_send)(
        f"bill_{invite_code.upper()}",
        {
            "type": "item_created",
            "item": payload_json,
        },
    )


def _broadcast_item_deleted(invite_code: str, item_id) -> None:
    async_to_sync(_channel_layer.group_send)(
        f"bill_{invite_code.upper()}",
        {
            "type": "item_deleted",
            "item_id": str(item_id),
        },
    )


def _receipt_job_payload(job: ReceiptJob) -> dict:
    return {
        "id": str(job.id),
        "sessionId": str(job.session_id),
        "status": job.status,
        "sourceFileName": job.source_file_name,
        "errorMessage": job.error_message,
        "progressCurrent": job.progress_current,
        "progressTotal": job.progress_total,
        "createdAt": job.created_at.isoformat() if job.created_at else None,
        "startedAt": job.started_at.isoformat() if job.started_at else None,
        "finishedAt": job.finished_at.isoformat() if job.finished_at else None,
    }


def _broadcast_receipt_job(invite_code: str, job: ReceiptJob, event_type: str) -> None:
    async_to_sync(_channel_layer.group_send)(
        f"bill_{invite_code.upper()}",
        {
            "type": "receipt_job_event",
            "event_type": event_type,
            "job": _receipt_job_payload(job),
        },
    )


def _is_reasonable_price_match(price_a: Decimal, price_b: Decimal, max_delta: Decimal = Decimal("0.50")) -> bool:
    return abs(price_a - price_b) <= max_delta


def _claim_item_for_user(item_id, user, expected_version: int | None, claim_quantity=None):
    from decimal import Decimal
    if claim_quantity is None:
        claim_quantity = Decimal("1")
    claim_quantity = Decimal(str(claim_quantity))
    try:
        with transaction.atomic():
            item = BillItem.objects.select_for_update().get(id=item_id)
            member = get_object_or_404(SessionMember, session=item.session, user=user)
            if expected_version is not None and item.version != expected_version:
                return Response(
                    {
                        "detail": "Item was updated by another user. Please refresh.",
                        "item": BillItemSerializer(item).data,
                    },
                    status=status.HTTP_409_CONFLICT,
                )
            existing_my_claim = ItemClaim.objects.filter(item=item, member=member).first()
            others_claimed = ItemClaim.objects.filter(item=item).exclude(member=member).aggregate(
                total=models.Sum("quantity")
            )["total"] or Decimal("0")

            item_total = Decimal(str(item.quantity))
            available = (item_total - others_claimed).quantize(Decimal("0.01"))
            if claim_quantity > available:
                return Response(
                    {
                        "detail": (
                            f"Cannot claim {claim_quantity}: only {available} remaining "
                            f"(out of {item_total})."
                        ),
                        "item": BillItemSerializer(item).data,
                    },
                    status=status.HTTP_409_CONFLICT,
                )

            if existing_my_claim:
                existing_my_claim.quantity = claim_quantity
                existing_my_claim.save(update_fields=["quantity", "updated_at"])
                claim = existing_my_claim
                created = False
            else:
                claim = ItemClaim.objects.create(
                    item=item,
                    member=member,
                    quantity=claim_quantity,
                    status=ItemClaim.Status.ACCEPTED,
                )
                created = True

            if item.locked_by is None:
                item.locked_by = member
                item.locked_at = timezone.now()
            item.version += 1
            item.save(update_fields=["locked_by", "locked_at", "version"])
    except BillItem.DoesNotExist:
        return Response({"detail": "Item not found."}, status=status.HTTP_404_NOT_FOUND)

    item.refresh_from_db()
    _broadcast_item(item.session.invite_code, item)

    return Response(ItemClaimSerializer(claim).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class SessionCreateView(APIView):
    def post(self, request):
        serializer = SessionCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        username = data["leader_username"]
        display_name = data.get("display_name") or username
        email = data.get("email")

        with transaction.atomic():
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"display_name": display_name, "email": email},
            )
            if not created:
                user.display_name = display_name
                user.email = email
                user.save(update_fields=["display_name", "email"])

            session = Session.objects.create(
                name=data["name"],
                invite_code=_create_unique_invite_code(),
                leader=user,
            )
            SessionMember.objects.create(
                session=session,
                user=user,
                role=SessionMember.Role.LEADER,
            )

        return Response(SessionSerializer(session).data, status=status.HTTP_201_CREATED)


class SessionJoinView(APIView):
    def post(self, request, session_id):
        session = get_object_or_404(Session, id=session_id)
        serializer = SessionJoinSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        username = data["username"]
        display_name = data.get("display_name") or username
        email = data.get("email")

        with transaction.atomic():
            user, created = User.objects.get_or_create(
                username=username,
                defaults={"display_name": display_name, "email": email},
            )
            if not created:
                user.display_name = display_name
                user.email = email
                user.save(update_fields=["display_name", "email"])

            try:
                member, _ = SessionMember.objects.get_or_create(
                    session=session,
                    user=user,
                    defaults={"role": SessionMember.Role.MEMBER},
                )
            except IntegrityError:
                member = SessionMember.objects.get(session=session, user=user)

        member_data = json.loads(json.dumps(SessionMemberSerializer(member).data, default=str))
        async_to_sync(_channel_layer.group_send)(
            f"bill_{session.invite_code.upper()}",
            {"type": "member_joined", "member": member_data},
        )
        return Response(SessionMemberSerializer(member).data, status=status.HTTP_201_CREATED)


class SessionUpdateView(APIView):
    def patch(self, request, session_id):
        session = get_object_or_404(Session, id=session_id)
        fields = []
        if 'tax_rate' in request.data:
            session.tax_rate = request.data['tax_rate']
            fields.append('tax_rate')
        if 'tip_percent' in request.data:
            session.tip_percent = request.data['tip_percent']
            fields.append('tip_percent')
        if fields:
            session.save(update_fields=fields)
        return Response(SessionSerializer(session).data)


class SessionItemsCreateView(APIView):
    def post(self, request, session_id):
        session = get_object_or_404(Session, id=session_id)
        serializer = BillItemCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        validated_data = serializer.validated_data

        matched_item, score = find_best_match(
            validated_data["name"],
            session.items.all(),
        )
        if matched_item and _is_reasonable_price_match(validated_data["price"], matched_item.price):
            with transaction.atomic():
                item = BillItem.objects.select_for_update().get(id=matched_item.id)
                BillItem.objects.filter(id=item.id).update(
                    quantity=models.F("quantity") + validated_data["quantity"],
                    version=models.F("version") + 1,
                )
                item.refresh_from_db()

            _broadcast_item(session.invite_code, item)
            payload = BillItemSerializer(item).data
            payload["merged"] = True
            payload["match_score"] = round(score, 3)
            return Response(payload, status=status.HTTP_200_OK)

        item = serializer.save(session=session)
        _broadcast_item_created(session.invite_code, item)
        payload = BillItemSerializer(item).data
        payload["merged"] = False
        return Response(payload, status=status.HTTP_201_CREATED)


class SessionReceiptUploadView(APIView):
    def post(self, request, session_id):
        session = get_object_or_404(Session, id=session_id)
        serializer = ReceiptUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)

        receipt_file = serializer.validated_data["receipt"]
        saved_name = _receipt_storage.save(receipt_file.name, receipt_file)
        relative_path = os.path.join("receipts", saved_name)

        job = ReceiptJob.objects.create(
            session=session,
            status=ReceiptJob.Status.QUEUED,
            source_file_name=receipt_file.name,
            image_path=relative_path,
            progress_current=0,
            progress_total=RECEIPT_PROGRESS_TOTAL,
        )
        enqueue_receipt_job(job.id)
        _broadcast_receipt_job(session.invite_code, job, "JOB_QUEUED")

        return Response(ReceiptJobSerializer(job).data, status=status.HTTP_201_CREATED)


class BillItemDetailView(APIView):
    def patch(self, request, item_id):
        with transaction.atomic():
            item = get_object_or_404(BillItem, id=item_id)
            serializer = BillItemUpdateSerializer(item, data=request.data, partial=True)
            serializer.is_valid(raise_exception=True)
            new_quantity = serializer.validated_data.get("quantity")
            if new_quantity is not None:
                from decimal import Decimal
                claimed_total = ItemClaim.objects.filter(item=item).aggregate(
                    total=models.Sum("quantity")
                )["total"] or Decimal("0")
                if Decimal(str(new_quantity)) < claimed_total:
                    return Response(
                        {
                            "detail": f"Cannot reduce quantity to {new_quantity}: "
                                      f"members have already claimed a total of {claimed_total}."
                        },
                        status=status.HTTP_409_CONFLICT,
                    )

            serializer.save()
            BillItem.objects.filter(id=item.id).update(version=models.F("version") + 1)
            item.refresh_from_db()

        _broadcast_item(item.session.invite_code, item)
        return Response(BillItemSerializer(item).data, status=status.HTTP_200_OK)

    def delete(self, request, item_id):
        item = get_object_or_404(BillItem, id=item_id)
        invite_code = item.session.invite_code
        item_id_val = item.id
        item.delete()
        _broadcast_item_deleted(invite_code, item_id_val)
        return Response(status=status.HTTP_204_NO_CONTENT)


class ClaimItemView(APIView):
    def post(self, request, item_id):
        serializer = ClaimItemRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        user = get_object_or_404(User, username=data["username"])
        return _claim_item_for_user(item_id=item_id, user=user, expected_version=data["version"], claim_quantity=data["quantity"])


class SessionClaimByQueryView(APIView):
    def post(self, request, session_id):
        session = get_object_or_404(Session, id=session_id)
        serializer = ClaimByQueryRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        user = get_object_or_404(User, username=data["username"])
        matched_item, score = find_best_match(data["query"], session.items.all())
        if not matched_item:
            return Response(
                {"detail": f"No bill item closely matches '{data['query']}'."},
                status=status.HTTP_404_NOT_FOUND,
            )

        claim_response = _claim_item_for_user(item_id=matched_item.id, user=user, expected_version=None)
        if claim_response.status_code not in {status.HTTP_200_OK, status.HTTP_201_CREATED}:
            return claim_response

        payload = dict(claim_response.data)
        payload["matched_item_id"] = str(matched_item.id)
        payload["matched_item_name"] = matched_item.name
        payload["match_score"] = round(score, 3)
        return Response(payload, status=claim_response.status_code)


class ReleaseItemView(APIView):
    def post(self, request, item_id):
        username = request.data.get("username", "").strip()
        if not username:
            return Response({"detail": "username is required."}, status=status.HTTP_400_BAD_REQUEST)
        user = get_object_or_404(User, username=username)

        with transaction.atomic():
            item = BillItem.objects.select_for_update().get(id=item_id)
            member = get_object_or_404(SessionMember, session=item.session, user=user)
            deleted_count, _ = ItemClaim.objects.filter(item=item, member=member).delete()
            if deleted_count == 0:
                return Response({"detail": "No active claim found."}, status=status.HTTP_404_NOT_FOUND)
            if item.locked_by == member:
                next_claim = ItemClaim.objects.filter(item=item).exclude(member=member).first()
                if next_claim:
                    item.locked_by = next_claim.member
                else:
                    item.locked_by = None
                    item.locked_at = None
            item.version += 1
            item.save(update_fields=["locked_by", "locked_at", "version"])
        item.refresh_from_db()  
        _broadcast_item(item.session.invite_code, item)
        return Response(BillItemSerializer(item).data, status=status.HTTP_200_OK)
