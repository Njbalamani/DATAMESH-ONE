from rest_framework import serializers

from .models import Organization


class OrganizationSerializer(serializers.ModelSerializer):
    class Meta:
        model = Organization
        fields = ["id", "name", "slug", "description", "industry", "is_active", "created_at", "updated_at"]
        read_only_fields = ["created_at", "updated_at"]
