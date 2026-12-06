from rest_framework.routers import DefaultRouter

from .views import DataProfileViewSet

router = DefaultRouter()
router.register(r"profiles", DataProfileViewSet, basename="data-profile")
urlpatterns = router.urls
