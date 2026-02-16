import graphene
from graphene_django import DjangoObjectType

from services.bills.models import BillItem, Session, SessionMember, User


class UserType(DjangoObjectType):
    class Meta:
        model = User
        fields = ("id", "username", "display_name", "email")


class SessionMemberType(DjangoObjectType):
    class Meta:
        model = SessionMember
        fields = ("id", "role", "is_online", "last_seen", "user")


class BillItemType(DjangoObjectType):
    class Meta:
        model = BillItem
        fields = ("id", "name", "price", "quantity", "version", "created_at")


class SessionType(DjangoObjectType):
    members = graphene.List(SessionMemberType)
    items = graphene.List(BillItemType)

    class Meta:
        model = Session
        fields = (
            "id",
            "name",
            "invite_code",
            "status",
            "tax_rate",
            "tip_percent",
            "leader",
            "created_at",
        )

    def resolve_members(self, info):
        return self.members.select_related("user").all()

    def resolve_items(self, info):
        return self.items.all().order_by("created_at")
