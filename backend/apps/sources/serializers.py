import os

from django.conf import settings
from rest_framework import serializers

from .models import ConnectionTest, DataConnection, DataSource

CSV_EXTENSIONS = {".csv"}
EXCEL_EXTENSIONS = {".xlsx", ".xls"}
ALLOWED_UPLOAD_EXTENSIONS = CSV_EXTENSIONS | EXCEL_EXTENSIONS


def validate_upload(upload, source_type=None):
    name = getattr(upload, "name", "") or ""
    extension = os.path.splitext(name)[1].lower()
    if extension not in ALLOWED_UPLOAD_EXTENSIONS:
        raise serializers.ValidationError("Only .csv, .xlsx and .xls files are supported.")
    if source_type == DataSource.CSV and extension not in CSV_EXTENSIONS:
        raise serializers.ValidationError("CSV data sources require a .csv file.")
    if source_type == DataSource.EXCEL and extension not in EXCEL_EXTENSIONS:
        raise serializers.ValidationError("Excel data sources require a .xlsx or .xls file.")
    max_bytes = settings.FILE_UPLOAD_MAX_MEMORY_SIZE
    if getattr(upload, "size", 0) > max_bytes:
        raise serializers.ValidationError(f"File exceeds the {max_bytes // (1024 * 1024)} MB upload limit.")
    return upload


class ConnectionTestSerializer(serializers.ModelSerializer):
    tested_by_name = serializers.CharField(source="tested_by.display_name", read_only=True)

    class Meta:
        model = ConnectionTest
        fields = ["id", "connection", "success", "message", "latency_ms", "details", "tested_by", "tested_by_name", "tested_at"]
        read_only_fields = ["tested_at"]


class DataConnectionSerializer(serializers.ModelSerializer):
    password = serializers.CharField(write_only=True, required=False, allow_blank=True)
    api_headers = serializers.JSONField(write_only=True, required=False)
    has_password = serializers.BooleanField(read_only=True)
    has_api_headers = serializers.BooleanField(read_only=True)

    class Meta:
        model = DataConnection
        fields = [
            "id", "host", "port", "database_name", "username", "password",
            "ssl_mode", "extra_options", "default_schema",
            "api_url", "api_headers", "file",
            "status", "last_tested_at", "last_test_message",
            "has_password", "has_api_headers", "created_at", "updated_at",
        ]
        read_only_fields = ["status", "last_tested_at", "last_test_message", "created_at", "updated_at"]

    def validate_file(self, value):
        if value:
            validate_upload(value)
        return value

    def create(self, validated_data):
        password = validated_data.pop("password", None)
        headers = validated_data.pop("api_headers", None)
        connection = DataConnection(**validated_data)
        if password:
            connection.set_password(password)
        if headers is not None:
            connection.set_api_headers(headers)
        connection.save()
        return connection

    def update(self, instance, validated_data):
        password = validated_data.pop("password", None)
        headers = validated_data.pop("api_headers", None)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        if password:
            instance.set_password(password)
        if headers is not None:
            instance.set_api_headers(headers)
        instance.save()
        return instance


class DataSourceSerializer(serializers.ModelSerializer):
    connection = DataConnectionSerializer(required=False)
    owner_name = serializers.CharField(source="owner.display_name", read_only=True)
    dataset_count = serializers.IntegerField(source="datasets.count", read_only=True)

    class Meta:
        model = DataSource
        fields = [
            "id", "name", "description", "source_type", "owner", "owner_name",
            "is_active", "connection", "dataset_count", "created_at", "updated_at",
        ]
        read_only_fields = ["created_at", "updated_at"]

    def create(self, validated_data):
        connection_data = validated_data.pop("connection", None)
        user = self.context["request"].user
        source = DataSource.objects.create(organization=user.organization, created_by=user, **validated_data)
        if connection_data is not None:
            serializer = DataConnectionSerializer(data=connection_data, context=self.context)
            serializer.is_valid(raise_exception=True)
            serializer.save(data_source=source)
        else:
            DataConnection.objects.create(data_source=source)
        return source

    def update(self, instance, validated_data):
        connection_data = validated_data.pop("connection", None)
        for key, value in validated_data.items():
            setattr(instance, key, value)
        instance.save()
        if connection_data is not None:
            connection = getattr(instance, "connection", None) or DataConnection.objects.create(data_source=instance)
            serializer = DataConnectionSerializer(connection, data=connection_data, partial=True, context=self.context)
            serializer.is_valid(raise_exception=True)
            serializer.save()
        return instance
