from django.conf import settings
from django.db import models
from django.utils import timezone

from apps.organizations.models import Organization
from services.crypto import decrypt_json, decrypt_text, encrypt_json, encrypt_text


class DataSource(models.Model):
    POSTGRES = "POSTGRES"
    MYSQL = "MYSQL"
    CSV = "CSV"
    EXCEL = "EXCEL"
    REST_API = "REST_API"
    MANAGED = "MANAGED"

    TYPE_CHOICES = [
        (POSTGRES, "PostgreSQL"),
        (MYSQL, "MySQL / MariaDB"),
        (CSV, "CSV File"),
        (EXCEL, "Excel Workbook"),
        (REST_API, "REST API"),
        (MANAGED, "Managed Storage"),
    ]

    organization = models.ForeignKey(Organization, on_delete=models.CASCADE, related_name="data_sources")
    name = models.CharField(max_length=160)
    description = models.TextField(blank=True)
    source_type = models.CharField(max_length=20, choices=TYPE_CHOICES)
    owner = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="owned_sources"
    )
    is_active = models.BooleanField(default=True)
    created_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="created_sources"
    )
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    class Meta:
        ordering = ["name"]
        constraints = [models.UniqueConstraint(fields=["organization", "name"], name="uniq_source_name_per_org")]

    def __str__(self):
        return f"{self.name} ({self.get_source_type_display()})"


class DataConnection(models.Model):
    STATUS_UNTESTED = "UNTESTED"
    STATUS_OK = "OK"
    STATUS_FAILED = "FAILED"
    STATUS_CHOICES = [
        (STATUS_UNTESTED, "Not tested"),
        (STATUS_OK, "Healthy"),
        (STATUS_FAILED, "Failed"),
    ]

    data_source = models.OneToOneField(DataSource, on_delete=models.CASCADE, related_name="connection")
    host = models.CharField(max_length=255, blank=True)
    port = models.PositiveIntegerField(null=True, blank=True)
    database_name = models.CharField(max_length=160, blank=True)
    username = models.CharField(max_length=160, blank=True)
    password_encrypted = models.BinaryField(null=True, blank=True)
    ssl_mode = models.CharField(max_length=30, blank=True, default="prefer")
    extra_options = models.JSONField(default=dict, blank=True)
    default_schema = models.CharField(max_length=160, blank=True)
    api_url = models.URLField(max_length=500, blank=True)
    api_headers_encrypted = models.BinaryField(null=True, blank=True)
    file = models.FileField(upload_to="uploads/%Y/%m/", null=True, blank=True)
    status = models.CharField(max_length=20, choices=STATUS_CHOICES, default=STATUS_UNTESTED)
    last_tested_at = models.DateTimeField(null=True, blank=True)
    last_test_message = models.CharField(max_length=500, blank=True)
    created_at = models.DateTimeField(default=timezone.now)
    updated_at = models.DateTimeField(auto_now=True)

    def set_password(self, raw):
        self.password_encrypted = encrypt_text(raw)

    def get_password(self):
        return decrypt_text(self.password_encrypted)

    def set_api_headers(self, headers):
        self.api_headers_encrypted = encrypt_json(headers)

    def get_api_headers(self):
        return decrypt_json(self.api_headers_encrypted)

    @property
    def has_password(self):
        return bool(self.password_encrypted)

    @property
    def has_api_headers(self):
        return bool(self.api_headers_encrypted)

    def __str__(self):
        return f"Connection for {self.data_source.name}"


class ConnectionTest(models.Model):
    connection = models.ForeignKey(DataConnection, on_delete=models.CASCADE, related_name="tests")
    success = models.BooleanField(default=False)
    message = models.CharField(max_length=500, blank=True)
    latency_ms = models.PositiveIntegerField(null=True, blank=True)
    details = models.JSONField(default=dict, blank=True)
    tested_by = models.ForeignKey(
        settings.AUTH_USER_MODEL, null=True, blank=True, on_delete=models.SET_NULL, related_name="connection_tests"
    )
    tested_at = models.DateTimeField(default=timezone.now)

    class Meta:
        ordering = ["-tested_at"]

    def __str__(self):
        return f"{self.connection_id} {'OK' if self.success else 'FAILED'}"
