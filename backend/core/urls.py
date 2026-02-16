from django.urls import path

from core.views import (
    BillItemDetailView,
    SessionByInviteView,
    SessionCreateView,
    SessionDetailView,
    SessionItemsView,
    SessionJoinView,
)

urlpatterns = [
    path("sessions/", SessionCreateView.as_view(), name="session-create"),
    path("sessions/by-invite/<str:invite_code>/", SessionByInviteView.as_view(), name="session-by-invite"),
    path("sessions/<uuid:session_id>/", SessionDetailView.as_view(), name="session-detail"),
    path("sessions/<uuid:session_id>/join/", SessionJoinView.as_view(), name="session-join"),
    path("sessions/<uuid:session_id>/items/", SessionItemsView.as_view(), name="session-items"),
    path("items/<uuid:item_id>/", BillItemDetailView.as_view(), name="item-detail"),
]
