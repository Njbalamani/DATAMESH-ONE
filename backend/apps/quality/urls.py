from rest_framework.routers import DefaultRouter

from .views import QualityResultViewSet, QualityRuleViewSet, QualityRunViewSet

router = DefaultRouter()
router.register(r"quality-rules", QualityRuleViewSet, basename="quality-rule")
router.register(r"quality-runs", QualityRunViewSet, basename="quality-run")
router.register(r"quality-results", QualityResultViewSet, basename="quality-result")
urlpatterns = router.urls
