from django.urls import path

from services.bills.rest.views import (
    BillItemDetailView,
    ClaimItemView,
    ReleaseItemView,
    SessionCreateView,
    SessionClaimByQueryView,
    SessionItemsCreateView,
    SessionJoinView,
    SessionReceiptUploadView,
    SessionUpdateView,
)

urlpatterns = [
    path("sessions/", SessionCreateView.as_view(), name="session-create"),
    path("sessions/<uuid:session_id>/join/", SessionJoinView.as_view(), name="session-join"),
    path("sessions/<uuid:session_id>/items/", SessionItemsCreateView.as_view(), name="session-item-create"),
    path("sessions/<uuid:session_id>/claim-by-query/", SessionClaimByQueryView.as_view(), name="session-claim-by-query"),
    path("sessions/<uuid:session_id>/upload-receipt/", SessionReceiptUploadView.as_view(), name="session-receipt-upload"),
    path('sessions/<uuid:session_id>/', SessionUpdateView.as_view()),
    path("items/<uuid:item_id>/", BillItemDetailView.as_view(), name="item-detail"),
    path("items/<uuid:item_id>/claim/", ClaimItemView.as_view(), name="item-claim"),
    path("items/<uuid:item_id>/release/", ReleaseItemView.as_view(), name="item-release"),
]
