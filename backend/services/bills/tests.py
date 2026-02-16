import json
from decimal import Decimal

from django.test import TestCase

from services.bills.models import BillItem, Session, SessionMember, User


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
          getSession(inviteCode: $inviteCode) {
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
        result = payload["data"]["getSession"]

        self.assertEqual(response.status_code, 200)
        self.assertEqual(result["leader"]["username"], "leader")
        self.assertEqual(len(result["members"]), 2)
        self.assertEqual(result["items"][0]["name"], "Pizza")
