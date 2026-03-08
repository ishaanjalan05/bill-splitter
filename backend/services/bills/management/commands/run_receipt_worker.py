import time
from decimal import Decimal
from pathlib import Path
import json

from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone

from django.conf import settings

from services.bills.models import BillItem, ReceiptJob, Session
from services.bills.ocr import extract_text, parse_receipt_text
from services.bills.queue import dequeue_receipt_job
from services.bills.rest.serializers import BillItemSerializer

RECEIPT_PROGRESS_TOTAL = 4


def _sanitize_text(value: object, *, max_length: int | None = None) -> str:
    text = str(value).replace("\x00", "")
    if max_length is not None:
        return text[:max_length]
    return text


def _default_items() -> list[dict]:
    return [
        {"name": "Burger", "price": Decimal("12.99"), "quantity": 1},
        {"name": "Fries", "price": Decimal("3.99"), "quantity": 1},
        {"name": "Cola", "price": Decimal("2.50"), "quantity": 1},
    ]


def _parse_receipt(job: ReceiptJob) -> list[dict]:
    path = Path(settings.MEDIA_ROOT) / job.image_path
    text = extract_text(path)
    items = parse_receipt_text(text)
    return items or _default_items()


def _job_payload(job: ReceiptJob) -> dict:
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


def _item_payload(item: BillItem) -> dict:
    payload = BillItemSerializer(item).data
    return json.loads(json.dumps(payload, default=str))


def _broadcast_job_event(job: ReceiptJob, event_type: str) -> None:
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return

    group_name = f"bill_{job.session.invite_code.upper()}"
    async_to_sync(channel_layer.group_send)(
        group_name,
        {
            "type": "receipt_job_event",
            "event_type": event_type,
            "job": _job_payload(job),
        },
    )


def _broadcast_item_created(job: ReceiptJob, item: BillItem) -> None:
    channel_layer = get_channel_layer()
    if channel_layer is None:
        return

    group_name = f"bill_{job.session.invite_code.upper()}"
    async_to_sync(channel_layer.group_send)(
        group_name,
        {
            "type": "item_created",
            "item": _item_payload(item),
        },
    )


class Command(BaseCommand):
    help = "Run the receipt processing worker"

    def add_arguments(self, parser):
        parser.add_argument("--once", action="store_true", help="Process a single queued job and exit")
        parser.add_argument("--timeout", type=int, default=5, help="Redis BLPOP timeout in seconds")

    def handle(self, *args, **options):
        process_once = options["once"]
        timeout = options["timeout"]

        self.stdout.write(self.style.SUCCESS("Receipt worker started"))

        while True:
            job_id = dequeue_receipt_job(timeout=timeout)
            if not job_id:
                if process_once:
                    self.stdout.write("No queued receipt jobs found.")
                    return
                continue

            try:
                job = ReceiptJob.objects.select_related("session").get(id=job_id)
            except ReceiptJob.DoesNotExist:
                self.stderr.write(f"ReceiptJob {job_id} not found; skipping")
                if process_once:
                    return
                continue

            self.stdout.write(
                f"Processing receipt job {job.id} for session {job.session_id} ({job.source_file_name})"
            )
            job.status = ReceiptJob.Status.PROCESSING
            job.started_at = timezone.now()
            job.progress_current = 1
            job.progress_total = RECEIPT_PROGRESS_TOTAL
            job.error_message = ""
            job.save(update_fields=["status", "started_at", "progress_current", "progress_total", "error_message"])
            _broadcast_job_event(job, "JOB_PROGRESS")

            if job.session.status != Session.Status.PROCESSING:
                job.session.status = Session.Status.PROCESSING
                job.session.save(update_fields=["status"])

            try:
                time.sleep(1)
                job.progress_current = 2
                job.progress_total = RECEIPT_PROGRESS_TOTAL
                job.save(update_fields=["progress_current", "progress_total"])
                _broadcast_job_event(job, "JOB_PROGRESS")

                with transaction.atomic():
                    job = ReceiptJob.objects.select_for_update().select_related("session").get(id=job.id)
                    if job.status == ReceiptJob.Status.COMPLETED:
                        self.stdout.write(f"Receipt job {job.id} already completed; skipping")
                        if process_once:
                            return
                        continue

                    items = _parse_receipt(job)
                    created_items: list[BillItem] = []
                    for item_data in items:
                        clean_name = _sanitize_text(item_data["name"], max_length=255).strip()
                        if not clean_name:
                            continue
                        created_items.append(
                            BillItem.objects.create(
                                session=job.session,
                                name=clean_name,
                                price=item_data["price"],
                                quantity=item_data["quantity"],
                            )
                        )

                    job.progress_current = 3
                    job.progress_total = RECEIPT_PROGRESS_TOTAL
                    job.save(update_fields=["progress_current", "progress_total"])

                for created_item in created_items:
                    _broadcast_item_created(job, created_item)

                job.refresh_from_db(fields=["progress_current", "progress_total", "status", "error_message"])
                _broadcast_job_event(job, "JOB_PROGRESS")

                time.sleep(1)

                with transaction.atomic():
                    job = ReceiptJob.objects.select_for_update().select_related("session").get(id=job.id)
                    job.status = ReceiptJob.Status.COMPLETED
                    job.finished_at = timezone.now()
                    job.progress_current = RECEIPT_PROGRESS_TOTAL
                    job.progress_total = RECEIPT_PROGRESS_TOTAL
                    job.save(update_fields=["status", "finished_at", "progress_current", "progress_total"])
                    _broadcast_job_event(job, "JOB_COMPLETED")

                    if job.session.status != Session.Status.ACTIVE:
                        job.session.status = Session.Status.ACTIVE
                        job.session.save(update_fields=["status"])

                self.stdout.write(
                    self.style.SUCCESS(
                        f"Completed receipt job {job.id} for session {job.session_id} with {job.session.items.count()} items"
                    )
                )
            except Exception as exc:
                job.status = ReceiptJob.Status.FAILED
                job.finished_at = timezone.now()
                job.error_message = _sanitize_text(exc, max_length=1000)
                if job.progress_total == 0:
                    job.progress_total = RECEIPT_PROGRESS_TOTAL
                job.save(update_fields=["status", "finished_at", "error_message", "progress_total"])
                _broadcast_job_event(job, "JOB_FAILED")

                if job.session.status != Session.Status.ACTIVE:
                    job.session.status = Session.Status.ACTIVE
                    job.session.save(update_fields=["status"])

                self.stderr.write(self.style.ERROR(f"Failed receipt job {job.id}: {exc}"))

            if process_once:
                return
