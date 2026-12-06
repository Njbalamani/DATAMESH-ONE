import csv

from django.http import HttpResponse
from rest_framework import viewsets
from rest_framework.decorators import action

from apps.accounts.models import Role
from apps.accounts.permissions import HasRequiredRole, OrganizationQuerysetMixin
from .models import AuditLog
from .serializers import AuditLogSerializer


class AuditLogViewSet(OrganizationQuerysetMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = AuditLogSerializer
    queryset = AuditLog.objects.select_related("user", "organization").all()
    required_roles = (Role.SUPER_ADMIN, Role.AUDITOR, Role.GOVERNANCE_MANAGER)
    permission_classes = [HasRequiredRole]
    filterset_fields = ["action", "resource_type", "user", "status_code"]
    search_fields = ["path", "resource_type", "user__username"]
    ordering_fields = ["created_at", "status_code"]

    @action(detail=False, methods=["get"])
    def export(self, request):
        queryset = self.filter_queryset(self.get_queryset())[:10000]
        response = HttpResponse(content_type="text/csv")
        response["Content-Disposition"] = 'attachment; filename="audit_log.csv"'
        writer = csv.writer(response)
        writer.writerow(["created_at", "user", "method", "path", "status_code", "resource_type", "resource_id", "ip_address"])
        for log in queryset:
            writer.writerow(
                [
                    log.created_at.isoformat(),
                    log.user.username if log.user else "",
                    log.method,
                    log.path,
                    log.status_code,
                    log.resource_type,
                    log.resource_id,
                    log.ip_address or "",
                ]
            )
        return response
