import uuid
from decimal import Decimal

from django.db import models


class User(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    username = models.CharField(max_length=150, unique=True)
    display_name = models.CharField(max_length=255)
    email = models.EmailField(null=True, blank=True)

    def __str__(self) -> str:
        return self.username


class Session(models.Model):
    class Status(models.TextChoices):
        ACTIVE = "ACTIVE", "Active"
        ARCHIVED = "ARCHIVED", "Archived"
        DELETED = "DELETED", "Deleted"
        WAITING = "WAITING", "Waiting"
        PROCESSING = "PROCESSING", "Processing"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    name = models.CharField(max_length=255)
    invite_code = models.CharField(max_length=32, unique=True)
    leader = models.ForeignKey(User, on_delete=models.CASCADE, related_name="led_sessions")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.ACTIVE)
    tax_rate = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0.00"))
    tip_percent = models.DecimalField(max_digits=6, decimal_places=2, default=Decimal("0.00"))
    created_at = models.DateTimeField(auto_now_add=True)

    def __str__(self) -> str:
        return self.name


class SessionMember(models.Model):
    class Role(models.TextChoices):
        LEADER = "LEADER", "Leader"
        MEMBER = "MEMBER", "Member"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="members")
    user = models.ForeignKey(User, on_delete=models.CASCADE, related_name="session_memberships")
    role = models.CharField(max_length=10, choices=Role.choices, default=Role.MEMBER)
    is_online = models.BooleanField(default=True)
    last_seen = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(fields=["session", "user"], name="unique_session_user_membership"),
        ]

    def __str__(self) -> str:
        return f"{self.user} @ {self.session}"


class BillItem(models.Model):
    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="items")
    name = models.CharField(max_length=255)
    price = models.DecimalField(max_digits=10, decimal_places=2)
    quantity = models.IntegerField(default=1)
    version = models.IntegerField(default=1)
    created_at = models.DateTimeField(auto_now_add=True)
    locked_by = models.ForeignKey(
        "SessionMember",
        null=True,
        blank=True,
        on_delete=models.SET_NULL,
        related_name="locked_items",
    )
    locked_at = models.DateTimeField(null=True, blank=True)

    def __str__(self) -> str:
        return self.name

class ItemClaim(models.Model):
    class Status(models.TextChoices):
        PENDING = "PENDING", "Pending"
        ACCEPTED = "ACCEPTED", "Accepted"
        REJECTED = "REJECTED", "Rejected"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    item = models.ForeignKey(BillItem, on_delete=models.CASCADE, related_name="claims")
    member = models.ForeignKey(SessionMember, on_delete=models.CASCADE, related_name="claims")
    quantity = models.DecimalField(max_digits=10, decimal_places=2, default=Decimal("1.00"))
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.PENDING)
    created_at = models.DateTimeField(auto_now_add=True)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        constraints = [
            models.UniqueConstraint(
                fields=["item", "member"],
                name="unique_item_member_claim",
            ),
        ]

    def __str__(self) -> str:
        return f"{self.member} → {self.item} ({self.status})"


class ReceiptJob(models.Model):
    class Status(models.TextChoices):
        QUEUED = "QUEUED", "Queued"
        PROCESSING = "PROCESSING", "Processing"
        COMPLETED = "COMPLETED", "Completed"
        FAILED = "FAILED", "Failed"

    id = models.UUIDField(primary_key=True, default=uuid.uuid4, editable=False)
    session = models.ForeignKey(Session, on_delete=models.CASCADE, related_name="receipt_jobs")
    status = models.CharField(max_length=20, choices=Status.choices, default=Status.QUEUED)
    source_file_name = models.CharField(max_length=255)
    image_path = models.CharField(max_length=500)
    error_message = models.TextField(blank=True, default="")
    progress_current = models.PositiveIntegerField(default=0)
    progress_total = models.PositiveIntegerField(default=0)
    created_at = models.DateTimeField(auto_now_add=True)
    started_at = models.DateTimeField(null=True, blank=True)
    finished_at = models.DateTimeField(null=True, blank=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self) -> str:
        return f"ReceiptJob {self.id} ({self.status})"
