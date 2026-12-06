from rest_framework.routers import DefaultRouter

from .views import DatasetColumnViewSet, DatasetTagViewSet, DatasetViewSet, SchemaVersionViewSet

router = DefaultRouter()
router.register(r"datasets", DatasetViewSet, basename="dataset")
router.register(r"dataset-columns", DatasetColumnViewSet, basename="dataset-column")
router.register(r"schema-versions", SchemaVersionViewSet, basename="schema-version")
router.register(r"dataset-tags", DatasetTagViewSet, basename="dataset-tag")
urlpatterns = router.urls
