from django.urls import path
from rest_framework.routers import DefaultRouter

from .views import LineageEdgeViewSet, LineageGraphView, LineageNodeViewSet, LineageSyncView

router = DefaultRouter()
router.register(r"lineage-nodes", LineageNodeViewSet, basename="lineage-node")
router.register(r"lineage-edges", LineageEdgeViewSet, basename="lineage-edge")

urlpatterns = [
    path("graph/", LineageGraphView.as_view(), name="lineage-graph"),
    path("sync/", LineageSyncView.as_view(), name="lineage-sync"),
    *router.urls,
]
