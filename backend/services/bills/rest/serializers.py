from rest_framework import serializers

from services.bills.models import BillItem, Session, SessionMember, User, ItemClaim, ReceiptJob


class BasicUserSerializer(serializers.ModelSerializer):
    class Meta:
        model = User
        fields = ["id", "username", "display_name", "email"]


class SessionCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    leader_username = serializers.CharField(max_length=150)
    display_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    email = serializers.EmailField(required=False, allow_null=True)

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("This field may not be blank.")
        return cleaned

    def validate_leader_username(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("This field may not be blank.")
        return cleaned


class SessionSerializer(serializers.ModelSerializer):
    leader = BasicUserSerializer(read_only=True)

    class Meta:
        model = Session
        fields = ["id", "name", "invite_code", "leader", "status", "tax_rate", "tip_percent", "created_at"]


class SessionJoinSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    display_name = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    email = serializers.EmailField(required=False, allow_null=True)

    def validate_username(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("This field may not be blank.")
        return cleaned


class SessionMemberSerializer(serializers.ModelSerializer):
    user = BasicUserSerializer(read_only=True)

    class Meta:
        model = SessionMember
        fields = ["id", "session", "user", "role", "is_online", "last_seen"]


class BillItemCreateSerializer(serializers.ModelSerializer):
    class Meta:
        model = BillItem
        fields = ["name", "price", "quantity"]

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("This field may not be blank.")
        return cleaned

    def validate_quantity(self, value: int) -> int:
        if value < 1:
            raise serializers.ValidationError("Ensure this value is greater than or equal to 1.")
        return value


class BillItemUpdateSerializer(serializers.ModelSerializer):
    class Meta:
        model = BillItem
        fields = ["name", "price", "quantity"]
        extra_kwargs = {
            "name": {"required": False},
            "price": {"required": False},
            "quantity": {"required": False},
        }

    def validate_name(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("This field may not be blank.")
        return cleaned

    def validate_quantity(self, value: int) -> int:
        if value < 1:
            raise serializers.ValidationError("Ensure this value is greater than or equal to 1.")
        return value


class ItemClaimSerializer(serializers.ModelSerializer):
    member_display = serializers.CharField(source="member.user.display_name", read_only=True)
    member_username = serializers.CharField(source="member.user.username", read_only=True)

    class Meta:
        model = ItemClaim
        fields = ["id", "item", "member", "member_display", "member_username", "quantity", "status", "created_at", "updated_at"]


class ClaimItemRequestSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    version = serializers.IntegerField(min_value=1)
    quantity = serializers.DecimalField(max_digits=10, decimal_places=2, min_value=0.01, default=1)


class ClaimByQueryRequestSerializer(serializers.Serializer):
    username = serializers.CharField(max_length=150)
    query = serializers.CharField(max_length=255)

    def validate_query(self, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise serializers.ValidationError("query is required.")
        return cleaned


class ReceiptUploadSerializer(serializers.Serializer):
    receipt = serializers.FileField()
    allowed_extensions = {".txt", ".csv", ".md", ".jpg", ".jpeg", ".png", ".heic", ".webp"}

    def validate_receipt(self, value):
        if not value.name:
            raise serializers.ValidationError("Uploaded file must have a name.")
        file_name = value.name.lower()
        if not any(file_name.endswith(ext) for ext in self.allowed_extensions):
            raise serializers.ValidationError("Unsupported receipt file type.")
        return value


class ReceiptJobSerializer(serializers.ModelSerializer):
    class Meta:
        model = ReceiptJob
        fields = [
            "id",
            "session",
            "status",
            "source_file_name",
            "image_path",
            "error_message",
            "progress_current",
            "progress_total",
            "created_at",
            "started_at",
            "finished_at",
        ]


class BillItemSerializer(serializers.ModelSerializer):
    locked_by_display = serializers.CharField(source="locked_by.user.display_name", read_only=True, default=None)
    claims = ItemClaimSerializer(many=True, read_only=True)

    class Meta:
        model = BillItem
        fields = [
            "id", "session", "name", "price", "quantity",
            "locked_by", "locked_by_display", "locked_at",
            "version", "created_at", "claims",
        ]
