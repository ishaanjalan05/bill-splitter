import graphene
from graphene_django import DjangoObjectType

from services.bills.models import BillItem, ItemClaim, ReceiptJob, Session, SessionMember, User


class UserType(DjangoObjectType):
    class Meta:
        model = User
        fields = ("id", "username", "display_name", "email")


class SessionMemberType(DjangoObjectType):
    class Meta:
        model = SessionMember
        fields = ("id", "role", "is_online", "last_seen", "user")


class ItemClaimType(DjangoObjectType):
    member_username = graphene.String()
    member_display_name = graphene.String()

    class Meta:
        model = ItemClaim
        fields = ("id", "status", "quantity", "created_at")

    def resolve_member_username(self, info):
        return self.member.user.username

    def resolve_member_display_name(self, info):
        return self.member.user.display_name


class BillItemType(DjangoObjectType):
    claims = graphene.List(ItemClaimType)

    class Meta:
        model = BillItem
        fields = ("id", "name", "price", "quantity", "version", "created_at")

    def resolve_claims(self, info):
        return self.claims.select_related("member__user").all()


class ReceiptJobType(DjangoObjectType):
    class Meta:
        model = ReceiptJob
        fields = (
            "id",
            "status",
            "source_file_name",
            "image_path",
            "error_message",
            "progress_current",
            "progress_total",
            "created_at",
            "started_at",
            "finished_at",
        )


class SessionType(DjangoObjectType):
    members = graphene.List(SessionMemberType)
    items = graphene.List(BillItemType)
    receipt_jobs = graphene.List(ReceiptJobType)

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
        return self.items.prefetch_related("claims__member__user").order_by("created_at")

    def resolve_receipt_jobs(self, info):
        return self.receipt_jobs.all().order_by("-created_at")
