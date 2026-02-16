import secrets
import string

from django.db import IntegrityError, transaction
from django.shortcuts import get_object_or_404
from rest_framework import status
from rest_framework.response import Response
from rest_framework.views import APIView

from core.models import BillItem, Session, SessionMember, User
from core.serializers import (
    BillItemCreateSerializer,
    BillItemSerializer,
    BillItemUpdateSerializer,
    SessionCreateSerializer,
    SessionJoinSerializer,
    SessionMemberSerializer,
    SessionSerializer,
)


def _generate_invite_code(length: int = 8) -> str:
    alphabet = string.ascii_uppercase + string.digits
    return "".join(secrets.choice(alphabet) for _ in range(length))


def _create_unique_invite_code() -> str:
    for _ in range(10):
        invite_code = _generate_invite_code()
        if not Session.objects.filter(invite_code=invite_code).exists():
            return invite_code
    raise RuntimeError("Unable to generate unique invite code")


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


class SessionByInviteView(APIView):
    def get(self, request, invite_code):
        session = get_object_or_404(Session.objects.select_related("leader"), invite_code=invite_code)
        return Response(SessionSerializer(session).data, status=status.HTTP_200_OK)


class SessionDetailView(APIView):
    def get(self, request, session_id):
        session = get_object_or_404(Session.objects.select_related("leader"), id=session_id)
        return Response(SessionSerializer(session).data, status=status.HTTP_200_OK)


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

        return Response(SessionMemberSerializer(member).data, status=status.HTTP_201_CREATED)


class SessionItemsView(APIView):
    def get(self, request, session_id):
        get_object_or_404(Session, id=session_id)
        items = BillItem.objects.filter(session_id=session_id).order_by("created_at")
        return Response(BillItemSerializer(items, many=True).data, status=status.HTTP_200_OK)

    def post(self, request, session_id):
        session = get_object_or_404(Session, id=session_id)
        serializer = BillItemCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        item = serializer.save(session=session)
        return Response(BillItemSerializer(item).data, status=status.HTTP_201_CREATED)


class BillItemDetailView(APIView):
    def patch(self, request, item_id):
        item = get_object_or_404(BillItem, id=item_id)
        serializer = BillItemUpdateSerializer(item, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        item.version += 1
        item.save(update_fields=["version"])
        return Response(BillItemSerializer(item).data, status=status.HTTP_200_OK)

    def delete(self, request, item_id):
        item = get_object_or_404(BillItem, id=item_id)
        item.delete()
        return Response(status=status.HTTP_204_NO_CONTENT)
