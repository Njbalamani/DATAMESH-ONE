from rest_framework.routers import DefaultRouter

from .views import (
    AccessRequestViewSet,
    DataClassificationViewSet,
    DatasetClassificationViewSet,
    DatasetPermissionViewSet,
    RetentionPolicyViewSet,
)

router = DefaultRouter()
router.register(r"classifications", DataClassificationViewSet, basename="classification")
router.register(r"dataset-classifications", DatasetClassificationViewSet, basename="dataset-classification")
router.register(r"access-requests", AccessRequestViewSet, basename="access-request")
router.register(r"dataset-permissions", DatasetPermissionViewSet, basename="dataset-permission")
router.register(r"retention-policies", RetentionPolicyViewSet, basename="retention-policy")
urlpatterns = router.urls
