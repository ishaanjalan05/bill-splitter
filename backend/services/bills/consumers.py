import json
from asgiref.sync import sync_to_async
from channels.generic.websocket import AsyncWebsocketConsumer


class BillConsumer(AsyncWebsocketConsumer):
    def _group_name(self) -> str:
        code = self.invite_code.upper().replace(" ", "_")
        return f"bill_{code}"

    async def connect(self):
        self.invite_code = self.scope["url_route"]["kwargs"]["invite_code"]
        self.group_name = self._group_name()
        from urllib.parse import parse_qs
        query_string = self.scope.get("query_string", b"").decode()
        params = parse_qs(query_string)
        self.username = params.get("username", [None])[0]
        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        if self.username:
            await self._set_online_status(True)
        await self.send(text_data=json.dumps({
            "type": "CONNECTED",
            "invite_code": self.invite_code,
        }))

    async def disconnect(self, close_code):
        if self.username:
            await self._set_online_status(False)
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

    @sync_to_async
    def _set_online_status(self, is_online: bool):
        from django.utils import timezone
        from services.bills.models import SessionMember
        SessionMember.objects.filter(
            session__invite_code=self.invite_code,
            user__username=self.username,
        ).update(is_online=is_online, last_seen=timezone.now())

    async def receive(self, text_data):
        pass

    async def item_updated(self, event):
        await self.send(text_data=json.dumps({
            "type": "ITEM_UPDATED",
            "item": event["item"],
        }))

    async def item_created(self, event):
        await self.send(text_data=json.dumps({
            "type": "ITEM_CREATED",
            "item": event["item"],
        }))

    async def item_deleted(self, event):
        await self.send(text_data=json.dumps({
            "type": "ITEM_DELETED",
            "item_id": event["item_id"],
        }))

    async def member_joined(self, event):
        await self.send(text_data=json.dumps({
            "type": "MEMBER_JOINED",
            "member": event["member"],
        }))

    async def receipt_job_event(self, event):
        await self.send(text_data=json.dumps({
            "type": event["event_type"],
            "job": event["job"],
        }))
