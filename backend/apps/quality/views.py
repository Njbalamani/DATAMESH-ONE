from django.db.models import Count, Q
from rest_framework import status, viewsets
from rest_framework.decorators import action
from rest_framework.exceptions import ValidationError
from rest_framework.response import Response

from apps.accounts.permissions import IsAdminOrReadOnly, OrganizationQuerysetMixin
from apps.catalog.models import Dataset
from .engine import evaluate_rule, run_dataset_rules
from .models import QualityResult, QualityRun, QualityRule
from .serializers import QualityResultSerializer, QualityRunSerializer, QualityRuleSerializer, RunRequestSerializer


class QualityRuleViewSet(OrganizationQuerysetMixin, viewsets.ModelViewSet):
    serializer_class = QualityRuleSerializer
    queryset = QualityRule.objects.select_related("dataset", "created_by").all()
    organization_field = "dataset__organization"
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = ["dataset", "rule_type", "severity", "is_active"]
    search_fields = ["name", "description", "column_name"]
    ordering_fields = ["name", "created_at", "severity"]

    @action(detail=True, methods=["post"])
    def run(self, request, pk=None):
        rule = self.get_object()
        try:
            run = evaluate_rule(rule, user=request.user)
        except Exception as exc:
            return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
        return Response(QualityRunSerializer(run).data, status=status.HTTP_201_CREATED)

    @action(detail=False, methods=["get"])
    def summary(self, request):
        dataset_id = request.query_params.get("dataset")
        queryset = self.get_queryset()
        if dataset_id:
            queryset = queryset.filter(dataset_id=dataset_id)
        rules = queryset.prefetch_related("runs")
        data = []
        for rule in rules:
            latest = rule.runs.order_by("-started_at").first()
            data.append(
                {
                    "rule_id": rule.id,
                    "name": rule.name,
                    "severity": rule.severity,
                    "column_name": rule.column_name,
                    "latest_status": latest.status if latest else None,
                    "latest_score": latest.score if latest else None,
                    "last_run": latest.started_at if latest else None,
                }
            )
        return Response({"results": data})


class QualityRunViewSet(OrganizationQuerysetMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = QualityRunSerializer
    queryset = QualityRun.objects.select_related("rule", "dataset", "executed_by").prefetch_related("results")
    organization_field = "dataset__organization"
    permission_classes = [IsAdminOrReadOnly]
    filterset_fields = ["dataset", "rule", "status"]
    ordering_fields = ["started_at", "score"]

    def create(self, request, *args, **kwargs):
        serializer = RunRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = request.user
        if serializer.validated_data.get("rule"):
            queryset = QualityRule.objects.filter(pk=serializer.validated_data["rule"])
            if not user.is_super_admin:
                queryset = queryset.filter(dataset__organization=user.organization)
            rule = queryset.first()
            if not rule:
                raise ValidationError({"rule": "Rule not found."})
            try:
                run = evaluate_rule(rule, user=user)
            except Exception as exc:
                return Response({"detail": str(exc)}, status=status.HTTP_400_BAD_REQUEST)
            return Response(QualityRunSerializer(run).data, status=status.HTTP_201_CREATED)

        queryset = Dataset.objects.filter(pk=serializer.validated_data["dataset"])
        if not user.is_super_admin:
            queryset = queryset.filter(organization=user.organization)
        dataset = queryset.first()
        if not dataset:
            raise ValidationError({"dataset": "Dataset not found."})
        runs = run_dataset_rules(dataset, user=user)
        return Response(
            {"count": len(runs), "results": QualityRunSerializer(runs, many=True).data},
            status=status.HTTP_201_CREATED,
        )

    @action(detail=False, methods=["get"])
    def overview(self, request):
        dataset_id = request.query_params.get("dataset")
        queryset = self.get_queryset()
        if dataset_id:
            queryset = queryset.filter(dataset_id=dataset_id)
        aggregates = queryset.values("status").annotate(count=Count("id"))
        return Response({"by_status": {row["status"]: row["count"] for row in aggregates}})

    @action(detail=False, methods=["get"])
    def trend(self, request):
        dataset_id = request.query_params.get("dataset")
        queryset = self.get_queryset()
        if dataset_id:
            queryset = queryset.filter(dataset_id=dataset_id)
        runs = queryset.order_by("started_at")[:200]
        return Response(
            {
                "results": [
                    {"date": r.started_at, "score": r.score, "status": r.status, "rule": r.rule_id}
                    for r in runs
                ]
            }
        )


class QualityResultViewSet(OrganizationQuerysetMixin, viewsets.ReadOnlyModelViewSet):
    serializer_class = QualityResultSerializer
    queryset = QualityResult.objects.select_related("run").all()
    organization_field = "run__dataset__organization"
    filterset_fields = ["run"]
