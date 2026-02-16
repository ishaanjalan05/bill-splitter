import graphene
from django.shortcuts import get_object_or_404

from services.bills.graphql.types import SessionType
from services.bills.models import Session


class Query(graphene.ObjectType):
    get_session = graphene.Field(SessionType, invite_code=graphene.String(required=True, name="inviteCode"))

    def resolve_get_session(self, info, invite_code):
        session_qs = Session.objects.select_related("leader").prefetch_related("members__user", "items")
        return get_object_or_404(session_qs, invite_code=invite_code)


schema = graphene.Schema(query=Query)
