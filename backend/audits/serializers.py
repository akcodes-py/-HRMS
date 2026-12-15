from rest_framework import serializers

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    user_name = serializers.SerializerMethodField()
    user_email = serializers.CharField(source="user.email", read_only=True, default="")
    tenant_slug = serializers.CharField(source="tenant.slug", read_only=True, default="")
    tenant_name = serializers.CharField(source="tenant.name", read_only=True, default="")

    class Meta:
        model = AuditLog
        fields = [
            "id",
            "user",
            "user_name",
            "user_email",
            "tenant",
            "tenant_slug",
            "tenant_name",
            "role",
            "tool_name",
            "status",
            "reason",
            "action",
            "model_name",
            "object_id",
            "description",
            "path",
            "method",
            "status_code",
            "ip_address",
            "user_agent",
            "metadata",
            "created_at",
        ]

    def get_user_name(self, obj):
        return obj.user.full_name if obj.user else "System"
