from django.urls import path
from services.bills.consumers import BillConsumer

websocket_urlpatterns = [
    path("ws/bill/<str:invite_code>/", BillConsumer.as_asgi()),
]
