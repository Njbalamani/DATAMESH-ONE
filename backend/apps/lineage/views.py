from rest_framework import status, viewsets
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from apps.accounts.permissions import IsAdminOrReadOnly, OrganizationQuerysetMixin
from apps.catalog.models import Dataset
from .models import LineageEdge, LineageNode
from .serializers import LineageEdgeSerializer, LineageNodeSerializer
from services.lineage import graph_for_dataset, sync_all_lineage, sync_foreign_key_lineage


class LineageNodeViewSet(OrganizationQuerysetMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = LineageNodeSerializer
    queryset = LineageNode.objects.select_related("dataset", "pipeline").all()
    filterset_fields = ["node_type", "dataset"]
    search_fields = ["name"]


class LineageEdgeViewSet(OrganizationQuerysetMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = LineageEdgeSerializer
    queryset = LineageEdge.objects.select_related("source", "target").all()
    filterset_fields = ["edge_type", "source", "target"]


class LineageGraphView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        dataset_id = request.query_params.get("dataset")
        if not dataset_id:
            return Response({"detail": "dataset query parameter is required."}, status=status.HTTP_400_BAD_REQUEST)
        queryset = Dataset.objects.all()
        if not request.user.is_super_admin:
            queryset = queryset.filter(organization=request.user.organization)
        try:
            dataset_pk = int(dataset_id)
        except (TypeError, ValueError):
            return Response({"detail": "dataset must be an integer id."}, status=status.HTTP_400_BAD_REQUEST)
        dataset = queryset.filter(pk=dataset_pk).first()
        if not dataset:
            return Response({"detail": "Dataset not found."}, status=status.HTTP_404_NOT_FOUND)
        try:
            depth = int(request.query_params.get("depth", 2))
        except (TypeError, ValueError):
            depth = 2
        depth = max(1, min(depth, 10))
        return Response(graph_for_dataset(dataset, depth=depth))


class LineageSyncView(APIView):
    permission_classes = [IsAdminOrReadOnly]

    def post(self, request):
        dataset_id = request.data.get("dataset")
        if dataset_id:
            queryset = Dataset.objects.filter(pk=dataset_id)
            if not request.user.is_super_admin:
                queryset = queryset.filter(organization=request.user.organization)
            dataset = queryset.first()
            if not dataset:
                return Response({"detail": "Dataset not found."}, status=status.HTTP_404_NOT_FOUND)
            created = sync_foreign_key_lineage(dataset)
            return Response({"created_edges": created, "dataset": dataset.id})
        organization = None if request.user.is_super_admin else request.user.organization
        created = sync_all_lineage(organization)
        return Response({"created_edges": created})
