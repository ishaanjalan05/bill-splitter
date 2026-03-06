from django.urls import path

from services.bills.rest.views import (
    BillItemDetailView,
    SessionCreateView,
    SessionItemsCreateView,
    SessionJoinView,
    ClaimItemView,
    ReleaseItemView,
)

urlpatterns = [
    path("sessions/", SessionCreateView.as_view(), name="session-create"),
    path("sessions/<uuid:session_id>/join/", SessionJoinView.as_view(), name="session-join"),
    path("sessions/<uuid:session_id>/items/", SessionItemsCreateView.as_view(), name="session-item-create"),
    path("items/<uuid:item_id>/", BillItemDetailView.as_view(), name="item-detail"),
    path("items/<uuid:item_id>/claim/", ClaimItemView.as_view(), name="item-claim"),
    path("items/<uuid:item_id>/release/", ReleaseItemView.as_view(), name="item-release"),
]
