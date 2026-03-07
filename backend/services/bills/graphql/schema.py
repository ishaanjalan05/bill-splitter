import graphene
from django.shortcuts import get_object_or_404

from services.bills.graphql.types import ReceiptJobType, SessionType
from services.bills.models import ReceiptJob, Session


class Query(graphene.ObjectType):
    session = graphene.Field(SessionType, invite_code=graphene.String(required=True, name="inviteCode"))
    receipt_job = graphene.Field(ReceiptJobType, id=graphene.UUID(required=True, name="id"))

    def resolve_session(self, info, invite_code):
        session_qs = Session.objects.select_related("leader").prefetch_related("members__user", "items", "receipt_jobs")
        return get_object_or_404(session_qs, invite_code=invite_code)

    def resolve_receipt_job(self, info, id):
        return get_object_or_404(ReceiptJob, id=id)


schema = graphene.Schema(query=Query)
