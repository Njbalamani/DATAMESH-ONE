from django.test import TestCase
from rest_framework.test import APIClient

from apps.catalog.models import SchemaVersion
from apps.lineage.models import LineageEdge, LineageNode
from tests.base import make_csv_source, make_dataset, make_organizations, make_user


class AnalyticsApiTests(TestCase):
    def setUp(self):
        self.org, self.other = make_organizations()
        self.user = make_user("manager", self.org, "GOVERNANCE_MANAGER")
        source = make_csv_source(self.org, owner=self.user)
        self.dataset = make_dataset(source, self.org, freshness_column="created_at")
        self.dataset.freshness_status = "STALE"
        self.dataset.save(update_fields=["freshness_status"])
        SchemaVersion.objects.create(dataset=self.dataset, version=1, columns_snapshot=[{"name": "id", "data_type": "int"}])
        SchemaVersion.objects.create(dataset=self.dataset, version=2, columns_snapshot=[{"name": "id", "data_type": "bigint"}])
        node = LineageNode.objects.create(organization=self.org, node_type=LineageNode.DATASET, name="a", dataset=self.dataset)
        target_dataset = make_dataset(source, self.org, name="target")
        target = LineageNode.objects.create(organization=self.org, node_type=LineageNode.DATASET, name="b", dataset=target_dataset)
        LineageEdge.objects.create(
            organization=self.org, source=node, target=target, edge_type=LineageEdge.TRANSFORMATION
        )
        other_source = make_csv_source(self.other, name="Other")
        make_dataset(other_source, self.other, name="other")
        self.client = APIClient()
        self.client.force_authenticate(self.user)

    def test_overview_includes_new_metrics(self):
        response = self.client.get("/api/analytics/overview/")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["datasets"], 2)
        self.assertEqual(body["stale_datasets"], 1)
        self.assertEqual(body["schema_changes_30d"], 2)
        self.assertEqual(body["lineage_edges"], 1)

    def test_schema_changes_detects_type_change(self):
        response = self.client.get("/api/analytics/schema-changes/")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["total"], 2)
        latest = next(row for row in body["results"] if row["version"] == 2)
        self.assertEqual(latest["type_changed"], ["id"])

    def test_freshness_endpoint_is_scoped(self):
        response = self.client.get("/api/analytics/freshness/")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["configured"], 1)
        self.assertEqual(body["stale"], 1)

    def test_lineage_and_usage_endpoints(self):
        lineage = self.client.get("/api/analytics/lineage/").json()
        self.assertEqual(lineage["nodes"], 2)
        self.assertEqual(lineage["edges"], 1)
        usage = self.client.get("/api/analytics/usage/").json()
        self.assertEqual(len(usage["results"]), 2)
