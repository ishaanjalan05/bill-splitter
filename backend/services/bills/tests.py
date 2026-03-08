import json
import tempfile
from decimal import Decimal
from pathlib import Path
from unittest.mock import Mock, patch

from django.core.files.uploadedfile import SimpleUploadedFile
from django.core.management import call_command
from django.test import SimpleTestCase, TestCase

from services.bills.models import BillItem, ItemClaim, ReceiptJob, Session, SessionMember, User
from services.bills.ocr import parse_receipt_text

EXPECTED_JOB_PAYLOAD_KEYS = {
    "id",
    "sessionId",
    "status",
    "sourceFileName",
    "errorMessage",
    "progressCurrent",
    "progressTotal",
    "createdAt",
    "startedAt",
    "finishedAt",
}


class ReceiptParserTests(SimpleTestCase):
    def test_filters_summary_and_payment_lines_but_keeps_tax(self):
        text = """\
268050194 GG CHICKEN BF 11.99
~ 268110010 GG SIRLOIN BF 12.99
NE SUBTOTAL 62.88
= IL TAX 2.23000 ON $56.39 1.26
EN TOTAL 64.81
X3922 CHARGE ~~ 64.81
"""
        parsed = parse_receipt_text(text)

        self.assertEqual(len(parsed), 3)
        self.assertEqual(parsed[0]["name"], "Gg Chicken Bf")
        self.assertEqual(parsed[0]["price"], Decimal("11.99"))
        self.assertEqual(parsed[1]["name"], "Gg Sirloin Bf")
        self.assertEqual(parsed[1]["price"], Decimal("12.99"))
        self.assertEqual(parsed[2]["name"], "Il Tax 2.23000 On $56.39")
        self.assertEqual(parsed[2]["price"], Decimal("1.26"))


def _group_send_payloads(fake_layer: Mock) -> list[dict]:
    return [call.args[1] for call in fake_layer.group_send.call_args_list]


def _receipt_job_events(fake_layer: Mock) -> list[dict]:
    return [payload for payload in _group_send_payloads(fake_layer) if payload["type"] == "receipt_job_event"]


def _item_created_events(fake_layer: Mock) -> list[dict]:
    return [payload for payload in _group_send_payloads(fake_layer) if payload["type"] == "item_created"]


class GraphQLSessionQueryTests(TestCase):
    def test_get_session_returns_nested_payload(self):
        leader = User.objects.create(username="leader", display_name="Leader")
        member_user = User.objects.create(username="alice", display_name="Alice")

        session = Session.objects.create(
            name="Dinner",
            invite_code="INV12345",
            leader=leader,
        )
        SessionMember.objects.create(session=session, user=leader, role=SessionMember.Role.LEADER)
        SessionMember.objects.create(session=session, user=member_user, role=SessionMember.Role.MEMBER)
        BillItem.objects.create(session=session, name="Pizza", price=Decimal("19.50"), quantity=2)

        query = """
        query GetSession($inviteCode: String!) {
          session(inviteCode: $inviteCode) {
            id
            name
            inviteCode
            leader {
              username
              displayName
            }
            members {
              role
              user {
                username
              }
            }
            items {
              name
              quantity
              price
            }
          }
        }
        """

        response = self.client.post(
            "/graphql",
            data=json.dumps({"query": query, "variables": {"inviteCode": session.invite_code}}),
            content_type="application/json",
        )

        payload = response.json()
        result = payload["data"]["session"]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(result["leader"]["username"], "leader")
        self.assertEqual(len(result["members"]), 2)
        self.assertEqual(result["items"][0]["name"], "Pizza")

    def test_get_session_includes_receipt_jobs(self):
        leader = User.objects.create(username="leader2", display_name="Leader 2")
        session = Session.objects.create(
            name="Dinner 2",
            invite_code="JOB12345",
            leader=leader,
        )
        ReceiptJob.objects.create(
            session=session,
            status=ReceiptJob.Status.QUEUED,
            source_file_name="receipt.jpg",
            image_path="receipts/receipt.jpg",
            progress_current=0,
            progress_total=4,
        )

        query = """
        query GetSession($inviteCode: String!) {
          session(inviteCode: $inviteCode) {
            id
            receiptJobs {
              id
              status
              sourceFileName
              progressCurrent
              progressTotal
            }
          }
        }
        """

        response = self.client.post(
            "/graphql",
            data=json.dumps({"query": query, "variables": {"inviteCode": session.invite_code}}),
            content_type="application/json",
        )

        payload = response.json()
        result = payload["data"]["session"]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(len(result["receiptJobs"]), 1)
        self.assertEqual(result["receiptJobs"][0]["status"], ReceiptJob.Status.QUEUED)
        self.assertEqual(result["receiptJobs"][0]["progressTotal"], 4)


class ReceiptUploadTests(TestCase):
    def test_upload_receipt_creates_queued_job_and_broadcasts_event(self):
        leader = User.objects.create(username="leader", display_name="Leader")
        session = Session.objects.create(
            name="Dinner",
            invite_code="UPLD1234",
            leader=leader,
        )

        fake_layer = Mock()
        with patch("services.bills.rest.views._channel_layer", fake_layer):
            with patch("services.bills.rest.views.async_to_sync", lambda fn: fn):
                with patch("services.bills.rest.views.enqueue_receipt_job", return_value=1):
                    response = self.client.post(
                        f"/api/sessions/{session.id}/upload-receipt/",
                        data={
                            "receipt": SimpleUploadedFile(
                                "receipt.txt",
                                b"burger 12.99\nfries 3.99",
                                content_type="text/plain",
                            )
                        },
                    )

        self.assertEqual(response.status_code, 201)
        payload = response.json()
        job = ReceiptJob.objects.get(id=payload["id"])

        self.assertEqual(job.session_id, session.id)
        self.assertEqual(job.status, ReceiptJob.Status.QUEUED)
        self.assertEqual(job.progress_current, 0)
        self.assertEqual(job.progress_total, 4)
        self.assertEqual(job.source_file_name, "receipt.txt")
        self.assertTrue(job.image_path.startswith("receipts/"))

        fake_layer.group_send.assert_called_once()
        call_payload = fake_layer.group_send.call_args.args[1]
        self.assertEqual(call_payload["type"], "receipt_job_event")
        self.assertEqual(call_payload["event_type"], "JOB_QUEUED")
        self.assertEqual(call_payload["job"]["status"], ReceiptJob.Status.QUEUED)
        self.assertEqual(call_payload["job"]["progressCurrent"], 0)
        self.assertEqual(call_payload["job"]["progressTotal"], 4)
        self.assertSetEqual(set(call_payload["job"].keys()), EXPECTED_JOB_PAYLOAD_KEYS)
        self.assertIsNotNone(call_payload["job"]["createdAt"])
        self.assertIsNone(call_payload["job"]["startedAt"])
        self.assertIsNone(call_payload["job"]["finishedAt"])


class ManualItemFuzzyMergeTests(TestCase):
    def setUp(self):
        self.leader = User.objects.create(username="merge_leader", display_name="Merge Leader")
        self.session = Session.objects.create(
            name="Merge Session",
            invite_code="MERGE123",
            leader=self.leader,
        )
        self.url = f"/api/sessions/{self.session.id}/items/"

    def test_merges_coke_into_coca_cola(self):
        existing = BillItem.objects.create(
            session=self.session,
            name="Coca-Cola",
            price=Decimal("2.50"),
            quantity=1,
        )

        response = self.client.post(
            self.url,
            data={"name": "Coke", "price": "2.50", "quantity": 1},
        )

        self.assertEqual(response.status_code, 200)
        self.assertEqual(BillItem.objects.filter(session=self.session).count(), 1)
        existing.refresh_from_db()
        self.assertEqual(existing.quantity, 2)

        payload = response.json()
        self.assertTrue(payload["merged"])
        self.assertEqual(payload["id"], str(existing.id))

    def test_does_not_merge_unrelated_names(self):
        BillItem.objects.create(
            session=self.session,
            name="Coca-Cola",
            price=Decimal("2.50"),
            quantity=1,
        )

        response = self.client.post(
            self.url,
            data={"name": "Burger", "price": "2.50", "quantity": 1},
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(BillItem.objects.filter(session=self.session).count(), 2)
        self.assertFalse(response.json()["merged"])

    def test_does_not_merge_when_price_difference_is_too_large(self):
        BillItem.objects.create(
            session=self.session,
            name="Coca-Cola",
            price=Decimal("2.50"),
            quantity=1,
        )

        response = self.client.post(
            self.url,
            data={"name": "Coke", "price": "9.50", "quantity": 1},
        )

        self.assertEqual(response.status_code, 201)
        self.assertEqual(BillItem.objects.filter(session=self.session).count(), 2)
        self.assertFalse(response.json()["merged"])


class ClaimByQueryTests(TestCase):
    def setUp(self):
        self.leader = User.objects.create(username="claim_leader", display_name="Claim Leader")
        self.alice = User.objects.create(username="alice_claim", display_name="Alice Claim")
        self.bob = User.objects.create(username="bob_claim", display_name="Bob Claim")

        self.session = Session.objects.create(
            name="Claim Session",
            invite_code="CLAIM123",
            leader=self.leader,
        )
        self.alice_member = SessionMember.objects.create(session=self.session, user=self.alice, role=SessionMember.Role.MEMBER)
        self.bob_member = SessionMember.objects.create(session=self.session, user=self.bob, role=SessionMember.Role.MEMBER)
        self.url = f"/api/sessions/{self.session.id}/claim-by-query/"

    def _post_claim_by_query(self, payload: dict):
        fake_layer = Mock()
        with patch("services.bills.rest.views._channel_layer", fake_layer):
            with patch("services.bills.rest.views.async_to_sync", lambda fn: fn):
                return self.client.post(
                    self.url,
                    data=payload,
                    content_type="application/json",
                )

    def test_claim_by_query_fuzzy_matches_and_claims_item(self):
        item = BillItem.objects.create(
            session=self.session,
            name="Coca-Cola",
            price=Decimal("2.50"),
            quantity=1,
        )

        response = self._post_claim_by_query({"username": self.alice.username, "query": "coke"})

        self.assertEqual(response.status_code, 201)
        payload = response.json()
        self.assertEqual(payload["matched_item_id"], str(item.id))
        self.assertEqual(payload["matched_item_name"], "Coca-Cola")
        self.assertGreaterEqual(payload["match_score"], 0.82)

        self.assertTrue(
            ItemClaim.objects.filter(item=item, member=self.alice_member, status=ItemClaim.Status.ACCEPTED).exists()
        )

    def test_claim_by_query_matches_cola_synonym(self):
        item = BillItem.objects.create(
            session=self.session,
            name="Coca-Cola",
            price=Decimal("2.50"),
            quantity=1,
        )

        response = self._post_claim_by_query({"username": self.alice.username, "query": "cola"})

        self.assertEqual(response.status_code, 201)
        payload = response.json()
        self.assertEqual(payload["matched_item_id"], str(item.id))
        self.assertEqual(payload["matched_item_name"], "Coca-Cola")
        self.assertGreaterEqual(payload["match_score"], 0.82)

    def test_claim_by_query_returns_404_when_no_match(self):
        BillItem.objects.create(
            session=self.session,
            name="French Fries",
            price=Decimal("3.99"),
            quantity=1,
        )

        response = self._post_claim_by_query({"username": self.alice.username, "query": "sushi"})

        self.assertEqual(response.status_code, 404)
        self.assertIn("No bill item closely matches", response.json()["detail"])

    def test_claim_by_query_keeps_existing_claim_capacity_protection(self):
        item = BillItem.objects.create(
            session=self.session,
            name="Coca-Cola",
            price=Decimal("2.50"),
            quantity=1,
            locked_by=self.bob_member,
        )
        ItemClaim.objects.create(item=item, member=self.bob_member, status=ItemClaim.Status.ACCEPTED)

        response = self._post_claim_by_query({"username": self.alice.username, "query": "coke"})

        self.assertEqual(response.status_code, 409)
        self.assertIn("fully claimed", response.json()["detail"])


class ReceiptWorkerStatusTests(TestCase):
    def test_worker_marks_job_completed_and_broadcasts_progress(self):
        leader = User.objects.create(username="worker_leader", display_name="Worker Leader")
        session = Session.objects.create(name="Worker Success", invite_code="WORK1234", leader=leader)

        with tempfile.TemporaryDirectory() as media_root:
            receipts_dir = Path(media_root) / "receipts"
            receipts_dir.mkdir(parents=True, exist_ok=True)
            (receipts_dir / "ok.txt").write_text("burger 12.99\n2x fries 3.99\n", encoding="utf-8")

            job = ReceiptJob.objects.create(
                session=session,
                status=ReceiptJob.Status.QUEUED,
                source_file_name="ok.txt",
                image_path="receipts/ok.txt",
                progress_current=0,
                progress_total=4,
            )

            fake_layer = Mock()
            with self.settings(MEDIA_ROOT=media_root, OCR_PROVIDER="mock"):
                with patch("services.bills.management.commands.run_receipt_worker.get_channel_layer", return_value=fake_layer):
                    with patch("services.bills.management.commands.run_receipt_worker.async_to_sync", lambda fn: fn):
                        with patch("services.bills.management.commands.run_receipt_worker.dequeue_receipt_job", return_value=str(job.id)):
                            with patch("services.bills.management.commands.run_receipt_worker.time.sleep", return_value=None):
                                call_command("run_receipt_worker", once=True, timeout=1)

            job.refresh_from_db()
            session.refresh_from_db()

            self.assertEqual(job.status, ReceiptJob.Status.COMPLETED)
            self.assertEqual(job.progress_current, 4)
            self.assertEqual(job.progress_total, 4)
            self.assertIsNotNone(job.started_at)
            self.assertIsNotNone(job.finished_at)
            self.assertEqual(session.status, Session.Status.ACTIVE)
            self.assertEqual(BillItem.objects.filter(session=session).count(), 2)

            receipt_events = _receipt_job_events(fake_layer)
            item_created_events = _item_created_events(fake_layer)

            self.assertEqual(
                [event["event_type"] for event in receipt_events],
                ["JOB_PROGRESS", "JOB_PROGRESS", "JOB_PROGRESS", "JOB_COMPLETED"],
            )
            self.assertEqual([event["job"]["progressCurrent"] for event in receipt_events], [1, 2, 3, 4])
            self.assertTrue(all(set(event["job"].keys()) == EXPECTED_JOB_PAYLOAD_KEYS for event in receipt_events))

            self.assertEqual(len(item_created_events), 2)
            item_names = sorted(event["item"]["name"] for event in item_created_events)
            self.assertEqual(item_names, ["Burger", "Fries"])
            for event in item_created_events:
                self.assertIn("id", event["item"])
                self.assertIn("session", event["item"])
                self.assertIn("price", event["item"])
                self.assertIn("quantity", event["item"])
                self.assertIn("version", event["item"])
                self.assertIn("claims", event["item"])

    def test_worker_marks_job_failed_and_broadcasts_failed_event(self):
        leader = User.objects.create(username="worker_fail", display_name="Worker Fail")
        session = Session.objects.create(name="Worker Failure", invite_code="WORKFAIL", leader=leader)

        with tempfile.TemporaryDirectory() as media_root:
            job = ReceiptJob.objects.create(
                session=session,
                status=ReceiptJob.Status.QUEUED,
                source_file_name="missing.txt",
                image_path="receipts/missing.txt",
                progress_current=0,
                progress_total=4,
            )

            fake_layer = Mock()
            with self.settings(MEDIA_ROOT=media_root, OCR_PROVIDER="mock"):
                with patch("services.bills.management.commands.run_receipt_worker.get_channel_layer", return_value=fake_layer):
                    with patch("services.bills.management.commands.run_receipt_worker.async_to_sync", lambda fn: fn):
                        with patch("services.bills.management.commands.run_receipt_worker.dequeue_receipt_job", return_value=str(job.id)):
                            with patch("services.bills.management.commands.run_receipt_worker.time.sleep", return_value=None):
                                call_command("run_receipt_worker", once=True, timeout=1)

            job.refresh_from_db()
            session.refresh_from_db()

            self.assertEqual(job.status, ReceiptJob.Status.FAILED)
            self.assertEqual(job.progress_total, 4)
            self.assertIsNotNone(job.started_at)
            self.assertIsNotNone(job.finished_at)
            self.assertIn("does not exist", job.error_message)
            self.assertEqual(session.status, Session.Status.ACTIVE)

            receipt_events = _receipt_job_events(fake_layer)
            item_created_events = _item_created_events(fake_layer)

            self.assertEqual(
                [event["event_type"] for event in receipt_events],
                ["JOB_PROGRESS", "JOB_PROGRESS", "JOB_FAILED"],
            )
            self.assertEqual(item_created_events, [])

            failed_job = receipt_events[-1]["job"]
            self.assertSetEqual(set(failed_job.keys()), EXPECTED_JOB_PAYLOAD_KEYS)
            self.assertEqual(failed_job["status"], ReceiptJob.Status.FAILED)
            self.assertTrue(failed_job["errorMessage"])

    def test_worker_sanitizes_nul_bytes_in_ocr_output(self):
        leader = User.objects.create(username="worker_nul", display_name="Worker NUL")
        session = Session.objects.create(name="Worker NUL", invite_code="WORKNUL1", leader=leader)

        with tempfile.TemporaryDirectory() as media_root:
            receipts_dir = Path(media_root) / "receipts"
            receipts_dir.mkdir(parents=True, exist_ok=True)
            (receipts_dir / "nul.txt").write_bytes(b"pizza\x00 10.00\nfries 3.50\n")

            job = ReceiptJob.objects.create(
                session=session,
                status=ReceiptJob.Status.QUEUED,
                source_file_name="nul.txt",
                image_path="receipts/nul.txt",
                progress_current=0,
                progress_total=4,
            )

            fake_layer = Mock()
            with self.settings(MEDIA_ROOT=media_root, OCR_PROVIDER="mock"):
                with patch("services.bills.management.commands.run_receipt_worker.get_channel_layer", return_value=fake_layer):
                    with patch("services.bills.management.commands.run_receipt_worker.async_to_sync", lambda fn: fn):
                        with patch("services.bills.management.commands.run_receipt_worker.dequeue_receipt_job", return_value=str(job.id)):
                            with patch("services.bills.management.commands.run_receipt_worker.time.sleep", return_value=None):
                                call_command("run_receipt_worker", once=True, timeout=1)

            job.refresh_from_db()
            self.assertEqual(job.status, ReceiptJob.Status.COMPLETED)

            names = list(BillItem.objects.filter(session=session).order_by("created_at").values_list("name", flat=True))
            self.assertEqual(names, ["Pizza", "Fries"])

    def test_worker_mock_provider_rejects_image_files(self):
        leader = User.objects.create(username="worker_mock_img", display_name="Worker Mock Img")
        session = Session.objects.create(name="Worker Mock Img", invite_code="WORKIMG1", leader=leader)

        with tempfile.TemporaryDirectory() as media_root:
            receipts_dir = Path(media_root) / "receipts"
            receipts_dir.mkdir(parents=True, exist_ok=True)
            (receipts_dir / "image.jpg").write_bytes(b"\xff\xd8\xff\xe0\x00\x10JFIF")

            job = ReceiptJob.objects.create(
                session=session,
                status=ReceiptJob.Status.QUEUED,
                source_file_name="image.jpg",
                image_path="receipts/image.jpg",
                progress_current=0,
                progress_total=4,
            )

            fake_layer = Mock()
            with self.settings(MEDIA_ROOT=media_root, OCR_PROVIDER="mock"):
                with patch("services.bills.management.commands.run_receipt_worker.get_channel_layer", return_value=fake_layer):
                    with patch("services.bills.management.commands.run_receipt_worker.async_to_sync", lambda fn: fn):
                        with patch("services.bills.management.commands.run_receipt_worker.dequeue_receipt_job", return_value=str(job.id)):
                            with patch("services.bills.management.commands.run_receipt_worker.time.sleep", return_value=None):
                                call_command("run_receipt_worker", once=True, timeout=1)

            job.refresh_from_db()
            self.assertEqual(job.status, ReceiptJob.Status.FAILED)
            self.assertIn("OCR_PROVIDER=mock only supports text fixtures", job.error_message)
