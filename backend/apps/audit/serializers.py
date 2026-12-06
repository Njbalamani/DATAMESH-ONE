from rest_framework import serializers

from .models import AuditLog


class AuditLogSerializer(serializers.ModelSerializer):
    user_name = serializers.CharField(source="user.display_name", read_only=True)
    organization_name = serializers.CharField(source="organization.name", read_only=True)

    class Meta:
        model = AuditLog
        fields = [
            "id", "organization", "organization_name", "user", "user_name", "action",
            "resource_type", "resource_id", "method", "path", "status_code",
            "ip_address", "user_agent", "request_body", "metadata", "created_at",
        ]
        read_only_fields = fields
