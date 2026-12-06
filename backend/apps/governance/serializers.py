from rest_framework import serializers

from .models import AccessRequest, DataClassification, DatasetClassification, DatasetPermission, RetentionPolicy


def _user_org(request):
    return getattr(request.user, "organization_id", None)


def _validate_dataset_org(serializer, dataset):
    request = serializer.context.get("request")
    if request and not request.user.is_super_admin and dataset.organization_id != _user_org(request):
        raise serializers.ValidationError("Dataset belongs to another organization.")
    return dataset


class DataClassificationSerializer(serializers.ModelSerializer):
    class Meta:
        model = DataClassification
        fields = ["id", "organization", "name", "level", "description", "color", "created_at"]
        read_only_fields = ["organization", "created_at"]

    def create(self, validated_data):
        validated_data["organization"] = self.context["request"].user.organization
        return super().create(validated_data)


class DatasetClassificationSerializer(serializers.ModelSerializer):
    classification_name = serializers.CharField(source="classification.name", read_only=True)
    dataset_name = serializers.CharField(source="dataset.name", read_only=True)
    assigned_by_name = serializers.CharField(source="assigned_by.display_name", read_only=True)

    class Meta:
        model = DatasetClassification
        fields = [
            "id", "dataset", "dataset_name", "classification", "classification_name",
            "reason", "assigned_by", "assigned_by_name", "assigned_at",
        ]
        read_only_fields = ["assigned_by", "assigned_at"]

    def validate_dataset(self, value):
        return _validate_dataset_org(self, value)

    def validate_classification(self, value):
        request = self.context.get("request")
        if request and not request.user.is_super_admin and value.organization_id != _user_org(request):
            raise serializers.ValidationError("Classification belongs to another organization.")
        return value

    def create(self, validated_data):
        validated_data["assigned_by"] = self.context["request"].user
        return super().create(validated_data)


class AccessRequestSerializer(serializers.ModelSerializer):
    dataset_name = serializers.CharField(source="dataset.name", read_only=True)
    requested_by_name = serializers.CharField(source="requested_by.display_name", read_only=True)
    reviewed_by_name = serializers.CharField(source="reviewed_by.display_name", read_only=True)

    class Meta:
        model = AccessRequest
        fields = [
            "id", "organization", "dataset", "dataset_name", "requested_by", "requested_by_name",
            "justification", "requested_access", "status", "reviewed_by", "reviewed_by_name",
            "review_comment", "expires_at", "created_at", "decided_at",
        ]
        read_only_fields = ["organization", "requested_by", "status", "reviewed_by", "decided_at", "created_at"]

    def validate_dataset(self, value):
        return _validate_dataset_org(self, value)

    def create(self, validated_data):
        user = self.context["request"].user
        validated_data["requested_by"] = user
        validated_data["organization"] = validated_data["dataset"].organization
        return super().create(validated_data)


class DatasetPermissionSerializer(serializers.ModelSerializer):
    dataset_name = serializers.CharField(source="dataset.name", read_only=True)
    user_name = serializers.CharField(source="user.display_name", read_only=True)
    role_name = serializers.CharField(source="role.name", read_only=True)

    class Meta:
        model = DatasetPermission
        fields = [
            "id", "dataset", "dataset_name", "user", "user_name", "role", "role_name",
            "can_read", "can_write", "can_manage", "granted_by", "expires_at", "created_at",
        ]
        read_only_fields = ["granted_by", "created_at"]

    def validate_dataset(self, value):
        return _validate_dataset_org(self, value)

    def validate(self, attrs):
        if not attrs.get("user") and not attrs.get("role"):
            raise serializers.ValidationError("Provide either a user or a role.")
        if attrs.get("user") and attrs.get("role"):
            raise serializers.ValidationError("Provide only one of user or role.")
        dataset = attrs.get("dataset") or getattr(self.instance, "dataset", None)
        request = self.context.get("request")
        if dataset and request and not request.user.is_super_admin:
            grantee = attrs.get("user")
            role = attrs.get("role")
            if grantee and grantee.organization_id != dataset.organization_id:
                raise serializers.ValidationError({"user": "User belongs to another organization."})
            if role and role.code == "SUPER_ADMIN":
                raise serializers.ValidationError({"role": "Dataset permissions cannot be granted to the Super Administrator role."})
        return attrs

    def create(self, validated_data):
        validated_data["granted_by"] = self.context["request"].user
        return super().create(validated_data)


class RetentionPolicySerializer(serializers.ModelSerializer):
    dataset_name = serializers.CharField(source="dataset.name", read_only=True)
    created_by_name = serializers.CharField(source="created_by.display_name", read_only=True)

    class Meta:
        model = RetentionPolicy
        fields = [
            "id", "organization", "dataset", "dataset_name", "retention_days", "action", "date_column",
            "is_active", "last_enforced_at", "last_enforced_rows", "created_by", "created_by_name",
            "created_at", "updated_at",
        ]
        read_only_fields = ["organization", "created_by", "last_enforced_at", "last_enforced_rows", "created_at", "updated_at"]

    def validate_dataset(self, value):
        return _validate_dataset_org(self, value)

    def create(self, validated_data):
        user = self.context["request"].user
        validated_data["organization"] = validated_data["dataset"].organization
        validated_data["created_by"] = user
        return super().create(validated_data)
