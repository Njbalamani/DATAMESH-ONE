import logging

from django.utils import timezone
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import IsAdminOrReadOnly, OrganizationQuerysetMixin
from services.connectors import get_connector
from services.discovery import discover_source
from .models import ConnectionTest, DataConnection, DataSource
from .serializers import ConnectionTestSerializer, DataSourceSerializer, DataConnectionSerializer, validate_upload

logger = logging.getLogger(__name__)


class DataSourceViewSet(OrganizationQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = DataSourceSerializer
    queryset = DataSource.objects.select_related("connection", "owner", "organization").all()
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = ["source_type", "is_active"]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "created_at", "source_type"]

    @action(detail=True, methods=["post"])
    def test(self, request, pk=None):
        source = self.get_object()
        try:
            connection = source.connection
        except DataConnection.DoesNotExist:
            return Response({"detail": "No connection configured."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            connector = get_connector(source)
            success, message, latency = connector.test()
            details = {}
        except Exception as exc:
            logger.warning("Connection test failed for source %s: %s", source.pk, exc)
            success, message, latency, details = False, str(exc)[:500], None, {"error": type(exc).__name__}

        connection.status = DataConnection.STATUS_OK if success else DataConnection.STATUS_FAILED
        connection.last_tested_at = timezone.now()
        connection.last_test_message = message
        connection.save(update_fields=["status", "last_tested_at", "last_test_message"])
        test = ConnectionTest.objects.create(
            connection=connection,
            success=success,
            message=message,
            latency_ms=latency,
            details=details,
            tested_by=request.user,
        )
        return Response(ConnectionTestSerializer(test).data)

    @action(detail=True, methods=["post"], url_path="upload")
    def upload(self, request, pk=None):
        source = self.get_object()
        if source.source_type not in (DataSource.CSV, DataSource.EXCEL):
            return Response({"detail": "Uploads are only supported for CSV and Excel sources."}, status=status.HTTP_400_BAD_REQUEST)
        upload = request.FILES.get("file")
        if not upload:
            return Response({"detail": "file is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            validate_upload(upload, source.source_type)
        except Exception as exc:
            detail = getattr(exc, "detail", None) or str(exc)
            return Response({"detail": detail}, status=status.HTTP_400_BAD_REQUEST)
        connection = source.connection
        connection.file = upload
        connection.status = DataConnection.STATUS_UNTESTED
        connection.save(update_fields=["file", "status"])
        return Response(DataSourceSerializer(source, context={"request": request}).data)

    @action(detail=True, methods=["post"])
    def discover(self, request, pk=None):
        source = self.get_object()
        try:
            summary = discover_source(source, user=request.user)
        except Exception as exc:
            logger.exception("Discovery failed for source %s", source.pk)
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        source.connection.status = DataConnection.STATUS_OK
        source.connection.last_tested_at = timezone.now()
        source.connection.save(update_fields=["status", "last_tested_at"])
        return Response(summary)

    @action(detail=True, methods=["get"])
    def tables(self, request, pk=None):
        source = self.get_object()
        try:
            connector = get_connector(source)
            tables = connector.list_tables(request.query_params.get("schema"))
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"results": tables})

    @action(detail=True, methods=["get"])
    def tests(self, request, pk=None):
        source = self.get_object()
        tests = ConnectionTest.objects.filter(connection=source.connection).select_related("tested_by")[:50]
        return Response(ConnectionTestSerializer(tests, many=True).data)

    @action(detail=True, methods=["get"])
    def columns(self, request, pk=None):
        source = self.get_object()
        table = request.query_params.get("table")
        if not table:
            return Response({"detail": "table query parameter is required."}, status=status.HTTP_400_BAD_REQUEST)
        try:
            connector = get_connector(source)
            columns = connector.get_columns(table, request.query_params.get("schema"))
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response({"results": columns})


class ConnectionTestViewSet(OrganizationQuerysetMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = ConnectionTestSerializer
    queryset = ConnectionTest.objects.select_related("connection", "tested_by").all()
    organization_field = "connection__data_source__organization"
    filterset_fields = ["connection", "success"]
