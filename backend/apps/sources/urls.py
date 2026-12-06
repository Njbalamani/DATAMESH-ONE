from rest_framework.routers import DefaultRouter

from .views import ConnectionTestViewSet, DataSourceViewSet

router = DefaultRouter()
router.register(r"datasources", DataSourceViewSet, basename="datasource")
router.register(r"connection-tests", ConnectionTestViewSet, basename="connection-test")
urlpatterns = router.urls
