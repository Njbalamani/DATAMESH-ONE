from rest_framework import serializers

from .models import Dataset, DatasetColumn, DatasetTag, SchemaVersion


def _validate_dataset_org(serializer, dataset):
    request = serializer.context.get("request")
    if request and not request.user.is_super_admin and dataset.organization_id != request.user.organization_id:
        raise serializers.ValidationError("Dataset belongs to another organization.")
    return dataset


class DatasetColumnSerializer(serializers.ModelSerializer):
    class Meta:
        model = DatasetColumn
        fields = [
            "id", "dataset", "name", "data_type", "ordinal_position", "nullable",
            "is_primary_key", "is_foreign_key", "is_pii", "sensitivity", "description",
        ]

    def validate_dataset(self, value):
        return _validate_dataset_org(self, value)


class SchemaVersionSerializer(serializers.ModelSerializer):
    created_by_name = serializers.CharField(source="created_by.display_name", read_only=True)

    class Meta:
        model = SchemaVersion
        fields = ["id", "dataset", "version", "columns_snapshot", "checksum", "created_by", "created_by_name", "created_at"]
        read_only_fields = ["checksum", "created_at"]

    def validate_dataset(self, value):
        return _validate_dataset_org(self, value)


class DatasetTagSerializer(serializers.ModelSerializer):
    class Meta:
        model = DatasetTag
        fields = ["id", "dataset", "tag", "created_at"]
        read_only_fields = ["created_at"]

    def validate_dataset(self, value):
        return _validate_dataset_org(self, value)


class DatasetSerializer(serializers.ModelSerializer):
    data_source_name = serializers.CharField(source="data_source.name", read_only=True)
    owner_name = serializers.CharField(source="owner.display_name", read_only=True)
    tags = serializers.SerializerMethodField()
    profile_score = serializers.SerializerMethodField()

    class Meta:
        model = Dataset
        fields = [
            "id", "organization", "data_source", "data_source_name", "name", "schema_name", "table_name",
            "description", "domain", "owner", "owner_name", "row_count", "column_count", "is_active",
            "last_discovered_at", "freshness_column", "freshness_threshold_hours", "last_data_at",
            "freshness_status", "freshness_checked_at", "tags", "profile_score", "created_at", "updated_at",
        ]
        read_only_fields = ["organization", "row_count", "column_count", "last_discovered_at", "created_at", "updated_at"]

    def get_tags(self, obj):
        return list(obj.tags.values_list("tag", flat=True))

    def get_profile_score(self, obj):
        latest = obj.profiles.order_by("-profiled_at").first() if hasattr(obj, "profiles") else None
        return latest.quality_score if latest else None

    def validate_data_source(self, value):
        request = self.context.get("request")
        if request and not request.user.is_super_admin and value.organization_id != request.user.organization_id:
            raise serializers.ValidationError("Data source belongs to another organization.")
        return value

    def validate_owner(self, value):
        request = self.context.get("request")
        if value and request and not request.user.is_super_admin and value.organization_id != request.user.organization_id:
            raise serializers.ValidationError("Owner belongs to another organization.")
        return value

    def validate(self, attrs):
        dataset = self.instance
        source = attrs.get("data_source") or (dataset.data_source if dataset else None)
        owner = attrs.get("owner") if "owner" in attrs else (dataset.owner if dataset else None)
        request = self.context.get("request")
        if owner and source and owner.organization_id != source.organization_id:
            raise serializers.ValidationError({"owner": "Owner must belong to the data source organization."})
        if request and not request.user.is_super_admin and source and source.organization_id != request.user.organization_id:
            raise serializers.ValidationError({"data_source": "Data source belongs to another organization."})
        freshness_column = attrs.get("freshness_column", dataset.freshness_column if dataset else "")
        if freshness_column and source:
            names = source.datasets.filter(pk=dataset.pk).first().columns.values_list("name", flat=True) if dataset else []
            if dataset and freshness_column not in names:
                raise serializers.ValidationError({"freshness_column": "Freshness column must exist on the dataset."})
        return attrs

    def create(self, validated_data):
        data_source = validated_data["data_source"]
        validated_data["organization"] = data_source.organization
        return super().create(validated_data)
