import json

from django.test import TestCase


class MilestoneApiTests(TestCase):
    def create_session(self, leader_username="leader"):
        response = self.client.post(
            "/api/sessions/",
            data={
                "name": "Dinner Session",
                "leader_username": leader_username,
                "display_name": "Team Lead",
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        return response.json()

    def create_item(self, session_id, name="Burger", price="12.50", quantity=2):
        response = self.client.post(
            f"/api/sessions/{session_id}/items/",
            data={
                "name": name,
                "price": price,
                "quantity": quantity,
            },
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        return response.json()

    def test_create_session(self):
        payload = self.create_session()
        self.assertEqual(payload["name"], "Dinner Session")
        self.assertIn("id", payload)
        self.assertIn("invite_code", payload)
        self.assertEqual(payload["leader"]["username"], "leader")

    def test_join_session(self):
        session = self.create_session()
        response = self.client.post(
            f"/api/sessions/{session['id']}/join/",
            data={"username": "alice", "display_name": "Alice"},
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 201)
        member = response.json()
        self.assertEqual(member["user"]["username"], "alice")
        self.assertEqual(member["role"], "MEMBER")

    def test_create_item(self):
        session = self.create_session()
        item = self.create_item(session["id"], name="Fries", price="4.25", quantity=1)
        self.assertEqual(item["name"], "Fries")
        self.assertEqual(item["version"], 1)
        self.assertEqual(item["quantity"], 1)

    def test_update_item(self):
        session = self.create_session()
        item = self.create_item(session["id"], name="Soda", price="3.00", quantity=1)
        response = self.client.patch(
            f"/api/items/{item['id']}/",
            data=json.dumps({"quantity": 3}),
            content_type="application/json",
        )
        self.assertEqual(response.status_code, 200)
        updated = response.json()
        self.assertEqual(updated["quantity"], 3)
        self.assertEqual(updated["version"], 2)

    def test_list_items(self):
        session = self.create_session()
        self.create_item(session["id"], name="Pizza", price="18.00", quantity=1)
        self.create_item(session["id"], name="Salad", price="7.50", quantity=2)
        response = self.client.get(f"/api/sessions/{session['id']}/items/")
        self.assertEqual(response.status_code, 200)
        payload = response.json()
        self.assertEqual(len(payload), 2)
