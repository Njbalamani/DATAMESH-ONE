from django.db.models import Count
from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import OrganizationQuerysetMixin
from .models import Alert
from .serializers import AlertSerializer


class AlertViewSet(OrganizationQuerysetMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = AlertSerializer
    queryset = Alert.objects.select_related("dataset", "pipeline", "source", "acknowledged_by", "resolved_by").all()
    filterset_fields = ["status", "severity", "alert_type", "dataset", "pipeline", "source"]
    search_fields = ["title", "message"]
    ordering_fields = ["created_at", "severity", "status"]

    @action(detail=True, methods=["post"])
    def acknowledge(self, request, pk=None):
        alert = self.get_object()
        if alert.status == Alert.RESOLVED:
            return Response({"detail": "Resolved alerts cannot be acknowledged."}, status=status.HTTP_400_BAD_REQUEST)
        alert.status = Alert.ACKNOWLEDGED
        alert.acknowledged_at = timezone.now()
        alert.acknowledged_by = request.user
        alert.save(update_fields=["status", "acknowledged_at", "acknowledged_by"])
        return Response(AlertSerializer(alert).data)

    @action(detail=True, methods=["post"])
    def resolve(self, request, pk=None):
        alert = self.get_object()
        alert.status = Alert.RESOLVED
        alert.resolved_at = timezone.now()
        alert.resolved_by = request.user
        alert.save(update_fields=["status", "resolved_at", "resolved_by"])
        return Response(AlertSerializer(alert).data)

    @action(detail=True, methods=["post"])
    def reopen(self, request, pk=None):
        alert = self.get_object()
        alert.status = Alert.OPEN
        alert.resolved_at = None
        alert.resolved_by = None
        alert.acknowledged_at = None
        alert.acknowledged_by = None
        alert.save(update_fields=["status", "resolved_at", "resolved_by", "acknowledged_at", "acknowledged_by"])
        return Response(AlertSerializer(alert).data)

    @action(detail=False, methods=["get"])
    def summary(self, request):
        queryset = self.get_queryset()
        by_status = {row["status"]: row["count"] for row in queryset.values("status").annotate(count=Count("id"))}
        by_severity = {
            row["severity"]: row["count"] for row in queryset.values("severity").annotate(count=Count("id"))
        }
        by_type = {
            row["alert_type"]: row["count"] for row in queryset.values("alert_type").annotate(count=Count("id"))
        }
        open_alerts = queryset.filter(status__in=[Alert.OPEN, Alert.ACKNOWLEDGED]).count()
        return Response(
            {"open": open_alerts, "by_status": by_status, "by_severity": by_severity, "by_type": by_type}
        )
