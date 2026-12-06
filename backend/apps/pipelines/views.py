from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.response import Response

from apps.accounts.permissions import IsAdminOrReadOnly, OrganizationQuerysetMixin
from .engine import execute_pipeline
from .models import ExecutionLog, Pipeline, PipelineExecution, TransformationDefinition
from .serializers import (
    ExecutionLogSerializer,
    PipelineExecutionSerializer,
    PipelineSerializer,
    RunPipelineSerializer,
    TransformationDefinitionSerializer,
)
from .tasks import run_pipeline_task


class PipelineViewSet(OrganizationQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = PipelineSerializer
    queryset = Pipeline.objects.select_related("source_dataset", "created_by", "organization").all()
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = ["is_active", "source_dataset"]
    search_fields = ["name", "description"]
    ordering_fields = ["name", "last_run_at", "created_at"]

    @action(detail=True, methods=["post"])
    def run(self, request, pk=None):
        pipeline = self.get_object()
        serializer = RunPipelineSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        execution = PipelineExecution.objects.create(
            pipeline=pipeline,
            trigger=PipelineExecution.TRIGGER_MANUAL,
            executed_by=request.user,
        )
        if serializer.validated_data.get("async_run"):
            run_pipeline_task.delay(execution.pk, request.user.pk)
            return Response(PipelineExecutionSerializer(execution).data, status=status.HTTP_202_ACCEPTED)
        try:
            execute_pipeline(execution, user=request.user)
        except Exception as exc:
            return Response(
                {"detail": str(exc), "execution": PipelineExecutionSerializer(execution).data},
                status=status.HTTP_400_BAD_REQUEST,
            )
        return Response(PipelineExecutionSerializer(execution).data, status=status.HTTP_201_CREATED)

    @action(detail=True, methods=["get"])
    def executions(self, request, pk=None):
        pipeline = self.get_object()
        executions = pipeline.executions.select_related("executed_by")[:50]
        return Response(PipelineExecutionSerializer(executions, many=True).data)


class TransformationDefinitionViewSet(OrganizationQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = TransformationDefinitionSerializer
    queryset = TransformationDefinition.objects.select_related("created_by").all()
    permission_classes = [IsAdminOrReadOnly]
    search_fields = ["name", "description"]


class PipelineExecutionViewSet(OrganizationQuerysetMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = PipelineExecutionSerializer
    queryset = PipelineExecution.objects.select_related("pipeline", "executed_by").all()
    organization_field = "pipeline__organization"
    filterset_fields = ["pipeline", "status", "trigger"]
    ordering_fields = ["id", "duration_ms"]

    @action(detail=True, methods=["get"])
    def logs(self, request, pk=None):
        execution = self.get_object()
        return Response(ExecutionLogSerializer(execution.logs.all(), many=True).data)


class ExecutionLogViewSet(OrganizationQuerysetMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = ExecutionLogSerializer
    queryset = ExecutionLog.objects.select_related("execution").all()
    organization_field = "execution__pipeline__organization"
    filterset_fields = ["execution", "level"]
