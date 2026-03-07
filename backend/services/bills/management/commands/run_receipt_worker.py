import time

from django.core.management.base import BaseCommand
from django.utils import timezone

from services.bills.models import ReceiptJob, Session
from services.bills.queue import dequeue_receipt_job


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

			self.stdout.write(f"Processing receipt job {job.id}")
			job.status = ReceiptJob.Status.PROCESSING
			job.started_at = timezone.now()
			job.progress_current = 1
			job.progress_total = 2
			job.error_message = ""
			job.save(update_fields=["status", "started_at", "progress_current", "progress_total", "error_message"])

			if job.session.status != Session.Status.PROCESSING:
				job.session.status = Session.Status.PROCESSING
				job.session.save(update_fields=["status"])

			time.sleep(1)

			job.status = ReceiptJob.Status.COMPLETED
			job.finished_at = timezone.now()
			job.progress_current = 2
			job.progress_total = 2
			job.save(update_fields=["status", "finished_at", "progress_current", "progress_total"])

			if job.session.status != Session.Status.ACTIVE:
				job.session.status = Session.Status.ACTIVE
				job.session.save(update_fields=["status"])

			self.stdout.write(self.style.SUCCESS(f"Completed receipt job {job.id}"))

			if process_once:
				return
