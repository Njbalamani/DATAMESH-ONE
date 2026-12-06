from rest_framework.routers import DefaultRouter

from .views import ExecutionLogViewSet, PipelineExecutionViewSet, PipelineViewSet, TransformationDefinitionViewSet

router = DefaultRouter()
router.register(r"pipelines", PipelineViewSet, basename="pipeline")
router.register(r"transformations", TransformationDefinitionViewSet, basename="transformation")
router.register(r"pipeline-executions", PipelineExecutionViewSet, basename="pipeline-execution")
router.register(r"execution-logs", ExecutionLogViewSet, basename="execution-log")
urlpatterns = router.urls
