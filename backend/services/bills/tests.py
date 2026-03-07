import json
from decimal import Decimal

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase

from services.bills.models import BillItem, ReceiptJob, Session, SessionMember, User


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
            progress_total=3,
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


class ReceiptUploadTests(TestCase):
  def test_upload_receipt_creates_queued_job(self):
    leader = User.objects.create(username="leader", display_name="Leader")
    session = Session.objects.create(
      name="Dinner",
      invite_code="UPLD1234",
      leader=leader,
    )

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
    self.assertEqual(job.source_file_name, "receipt.txt")
    self.assertTrue(job.image_path.startswith("receipts/"))
