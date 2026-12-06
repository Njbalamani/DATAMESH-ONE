from django.db.models import Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.accounts.permissions import IsAdminOrReadOnly, OrganizationQuerysetMixin
from apps.catalog.models import Dataset
from .models import DataProfile
from .serializers import DataProfileSerializer, ProfileCreateSerializer
from .services import profile_dataset
from .tasks import profile_dataset_task


class DataProfileViewSet(OrganizationQuerysetMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = DataProfileSerializer
    queryset = DataProfile.objects.select_related("dataset", "profiled_by").prefetch_related("column_profiles")
    organization_field = "dataset__organization"
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = ["dataset", "status"]
    ordering_fields = ["profiled_at", "quality_score"]

    def _dataset_for_user(self, request, dataset_id):
        queryset = Dataset.objects.filter(pk=dataset_id)
        if not request.user.is_super_admin:
            queryset = queryset.filter(organization=request.user.organization)
        dataset = queryset.first()
        if not dataset:
            raise ValidationError({"dataset": "Dataset not found."})
        return dataset

    def create(self, request, *args, **kwargs):
        serializer = ProfileCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        dataset = self._dataset_for_user(request, serializer.validated_data["dataset"])
        profile = DataProfile.objects.create(dataset=dataset, profiled_by=request.user)
        if serializer.validated_data.get("async_run"):
            profile_dataset_task.delay(profile.pk, request.user.pk)
            return Response(DataProfileSerializer(profile).data, status=status.HTTP_202_ACCEPTED)
        try:
            profile_dataset(profile, user=request.user)
        except Exception as exc:
            return Response(
                {"detail": str(exc), "profile": DataProfileSerializer(profile).data},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(DataProfileSerializer(profile).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["post"])
    def rerun(self, request, pk=None):
        previous = self.get_object()
        profile = DataProfile.objects.create(dataset=previous.dataset, profiled_by=request.user)
        if request.data.get("async_run"):
            profile_dataset_task.delay(profile.pk, request.user.pk)
            return Response(DataProfileSerializer(profile).data, status=status.HTTP_202_ACCEPTED)
        try:
            profile_dataset(profile, user=request.user)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(DataProfileSerializer(profile).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"])
    def latest(self, request):
        dataset_id = request.query_params.get("dataset")
        if not dataset_id:
            return Response({"detail": "dataset query parameter is required."}, status=status.HTTP_400_BAD_REQUEST)
        queryset = self.get_queryset().filter(dataset_id=dataset_id).order_by("-profiled_at")
        profile = queryset.first()
        if not profile:
            return Response({"detail": "No profiles for this dataset."}, status=status.HTTP_404_NOT_FOUND)
        return Response(DataProfileSerializer(profile).data)
