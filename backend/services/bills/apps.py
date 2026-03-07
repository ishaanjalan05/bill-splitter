import os
import threading

from django.apps import AppConfig


_worker_thread_started = False


def _run_receipt_worker_forever() -> None:
    from django.core.management import call_command

    call_command("run_receipt_worker", timeout=1)


class BillsConfig(AppConfig):
    default_auto_field = "django.db.models.BigAutoField"
    name = "services.bills"

    def ready(self):
        global _worker_thread_started

        if _worker_thread_started:
            return

        from django.conf import settings

        if not settings.DEBUG or not settings.AUTO_START_RECEIPT_WORKER:
            return

        if os.environ.get("RUN_MAIN") != "true":
            return

        worker_thread = threading.Thread(target=_run_receipt_worker_forever, daemon=True, name="receipt-worker")
        worker_thread.start()
        _worker_thread_started = True
