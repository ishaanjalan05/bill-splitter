import json

from channels.generic.websocket import AsyncWebsocketConsumer


class BillConsumer(AsyncWebsocketConsumer):
    def _group_name(self) -> str:
        code = self.invite_code.upper().replace(" ", "_")
        return f"bill_{code}"

    async def connect(self):
        self.invite_code = self.scope["url_route"]["kwargs"]["invite_code"]
        self.group_name = self._group_name()

        await self.channel_layer.group_add(self.group_name, self.channel_name)
        await self.accept()
        await self.send(text_data=json.dumps({
            "type": "CONNECTED",
            "invite_code": self.invite_code,
        }))

    async def disconnect(self, close_code):
        await self.channel_layer.group_discard(self.group_name, self.channel_name)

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
