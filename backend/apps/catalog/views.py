from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import IsAdminOrReadOnly, OrganizationQuerysetMixin, can_access_dataset_data
from services.connectors import get_connector
from .models import Dataset, DatasetColumn, DatasetTag, SchemaVersion
from .serializers import DatasetColumnSerializer, DatasetSerializer, DatasetTagSerializer, SchemaVersionSerializer


class DatasetViewSet(OrganizationQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = DatasetSerializer
    queryset = Dataset.objects.select_related("data_source", "owner", "organization").all()
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = ["domain", "data_source", "is_active", "owner", "schema_name"]
    search_fields = ["name", "description", "table_name"]
    ordering_fields = ["name", "row_count", "column_count", "updated_at"]

    @action(detail=True, methods=["get"])
    def columns(self, request, pk=None):
        dataset = self.get_object()
        return Response(DatasetColumnSerializer(dataset.columns.all(), many=True).data)

    @action(detail=True, methods=["get"])
    def schema_history(self, request, pk=None):
        dataset = self.get_object()
        versions = dataset.versions.select_related("created_by").all()[:30]
        return Response(SchemaVersionSerializer(versions, many=True).data)

    @action(detail=True, methods=["get"], url_path="schema")
    def schema(self, request, pk=None):
        return self.schema_history(request, pk)

    @action(detail=True, methods=["get"])
    def preview(self, request, pk=None):
        dataset = self.get_object()
        if not can_access_dataset_data(request.user, dataset):
            return Response({"detail": "You do not have access to this dataset. Submit an access request."}, status=status.HTTP_403_FORBIDDEN)
        try:
            limit = min(int(request.query_params.get("limit", 20)), 200)
        except ValueError:
            limit = 20
        try:
            connector = get_connector(dataset.data_source)
            table = dataset.table_name or dataset.name
            chunks = connector.iter_data(table, dataset.schema_name, limit=limit)
            frames = []
            remaining = limit
            for chunk in chunks:
                frames.append(chunk.head(remaining))
                remaining -= len(frames[-1])
                if remaining <= 0:
                    break
            if not frames:
                return Response({"columns": [], "rows": []})
            import pandas as pd
            frame = pd.concat(frames, ignore_index=True)
            frame = frame.astype(object).where(pd.notna(frame), None)
            return Response({"columns": [str(c) for c in frame.columns], "rows": frame.to_dict(orient="records")})
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)

    @action(detail=True, methods=["post", "delete"], url_path="tags")
    def tags(self, request, pk=None):
        dataset = self.get_object()
        tag = (request.data.get("tag") or request.query_params.get("tag") or "").strip()
        if not tag:
            return Response({"detail": "tag is required."}, status=status.HTTP_400_BAD_REQUEST)
        if request.method == "DELETE":
            deleted, _ = dataset.tags.filter(tag=tag).delete()
            return Response({"deleted": deleted})
        obj, created = DatasetTag.objects.get_or_create(dataset=dataset, tag=tag)
        return Response(DatasetTagSerializer(obj).data, status=status.HTTP_201_CREATED if created else status.HTTP_200_OK)


class DatasetColumnViewSet(OrganizationQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = DatasetColumnSerializer
    queryset = DatasetColumn.objects.select_related("dataset").all()
    organization_field = "dataset__organization"
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = ["dataset", "is_pii", "sensitivity", "is_primary_key"]
    search_fields = ["name", "description"]
    http_method_names = ["get", "patch", "head", "options"]


class SchemaVersionViewSet(OrganizationQuerysetMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = SchemaVersionSerializer
    queryset = SchemaVersion.objects.select_related("dataset", "created_by").all()
    organization_field = "dataset__organization"
    filterset_fields = ["dataset"]


class DatasetTagViewSet(OrganizationQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = DatasetTagSerializer
    queryset = DatasetTag.objects.select_related("dataset").all()
    organization_field = "dataset__organization"
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = ["dataset", "tag"]
