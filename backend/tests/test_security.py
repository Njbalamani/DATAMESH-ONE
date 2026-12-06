from datetime import timedelta

from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import TestCase
from django.utils import timezone
from rest_framework.test import APIClient

from apps.catalog.models import Dataset
from apps.governance.models import AccessRequest, DatasetPermission
from apps.quality.models import QualityRule
from apps.sources.models import ConnectionTest, DataSource
from tests.base import (
    MediaMixin,
    make_csv_source,
    make_dataset,
    make_organizations,
    make_user,
)


class DatasetAccessTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.org, self.other_org = make_organizations()
        self.admin = make_user("admin", self.org, "SUPER_ADMIN", is_superuser=True, is_staff=True)
        self.analyst = make_user("analyst", self.org, "DATA_ANALYST")
        self.viewer = make_user("viewer", self.org, "READ_ONLY")
        self.outsider = make_user("outsider", self.other_org, "DATA_ANALYST")
        source = make_csv_source(self.org, owner=self.admin)
        self.dataset = make_dataset(source, self.org)
        self.client = APIClient()

    def test_preview_requires_dataset_permission_for_read_only_users(self):
        self.client.force_authenticate(self.viewer)
        url = f"/api/catalog/datasets/{self.dataset.pk}/preview/"
        self.assertEqual(self.client.get(url).status_code, 403)
        DatasetPermission.objects.create(dataset=self.dataset, user=self.viewer, can_read=True)
        self.assertEqual(self.client.get(url).status_code, 200)

    def test_preview_allows_analyst_and_blocks_other_organization(self):
        self.client.force_authenticate(self.analyst)
        self.assertEqual(self.client.get(f"/api/catalog/datasets/{self.dataset.pk}/preview/").status_code, 200)
        self.client.force_authenticate(self.outsider)
        self.assertEqual(self.client.get(f"/api/catalog/datasets/{self.dataset.pk}/preview/").status_code, 404)

    def test_expired_permission_is_rejected(self):
        DatasetPermission.objects.create(
            dataset=self.dataset,
            user=self.viewer,
            can_read=True,
            expires_at=timezone.now() - timedelta(hours=1),
        )
        self.client.force_authenticate(self.viewer)
        self.assertEqual(self.client.get(f"/api/catalog/datasets/{self.dataset.pk}/preview/").status_code, 403)


class CrossOrganizationTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.org, self.other_org = make_organizations()
        self.engineer = make_user("engineer", self.org, "DATA_ENGINEER")
        self.manager = make_user("manager", self.org, "GOVERNANCE_MANAGER")
        self.other_admin = make_user("otheradmin", self.other_org, "SUPER_ADMIN", is_superuser=True, is_staff=True)
        self.other_source = make_csv_source(self.other_org, owner=self.other_admin, name="Other")
        self.other_dataset = make_dataset(self.other_source, self.other_org, name="other")
        self.client = APIClient()
        self.client.force_authenticate(self.engineer)

    def test_cannot_create_dataset_from_other_organization_source(self):
        response = self.client.post(
            "/api/catalog/datasets/",
            {"data_source": self.other_source.pk, "name": "stolen", "table_name": "stolen"},
        )
        self.assertEqual(response.status_code, 400)

    def test_cannot_request_access_to_other_organization_dataset(self):
        response = self.client.post(
            "/api/governance/access-requests/",
            {"dataset": self.other_dataset.pk, "justification": "need it"},
        )
        self.assertEqual(response.status_code, 400)

    def test_cannot_assign_other_organization_classification(self):
        response = self.client.post(
            "/api/governance/dataset-classifications/",
            {"dataset": self.other_dataset.pk, "classification": 1},
        )
        self.assertEqual(response.status_code, 400)

    def test_quality_rule_requires_existing_column_and_dataset_in_org(self):
        source = make_csv_source(self.org, owner=self.engineer, name="Mine")
        dataset = make_dataset(source, self.org, name="mine")
        bad = self.client.post(
            "/api/quality/quality-rules/",
            {"dataset": dataset.pk, "name": "bad", "rule_type": "NOT_NULL", "column_name": "missing"},
        )
        self.assertEqual(bad.status_code, 400)
        foreign = self.client.post(
            "/api/quality/quality-rules/",
            {"dataset": self.other_dataset.pk, "name": "bad", "rule_type": "NOT_NULL", "column_name": "name"},
        )
        self.assertIn(foreign.status_code, (400, 404))

    def test_connection_tests_are_organization_scoped(self):
        conn = self.other_source.connection
        ConnectionTest.objects.create(connection=conn, success=True, message="ok")
        response = self.client.get("/api/sources/connection-tests/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 0)


class AccessRequestWorkflowTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.org, _ = make_organizations()
        self.owner = make_user("owner", self.org, "DATA_OWNER")
        self.requester = make_user("requester", self.org, "DATA_ANALYST")
        self.other = make_user("other", self.org, "DATA_ANALYST")
        source = make_csv_source(self.org, owner=self.owner)
        self.dataset = make_dataset(source, self.org)
        self.client = APIClient()

    def test_only_requester_can_edit_pending_request(self):
        access_request = AccessRequest.objects.create(
            organization=self.org,
            dataset=self.dataset,
            requested_by=self.requester,
            justification="job",
        )
        url = f"/api/governance/access-requests/{access_request.pk}/"
        self.client.force_authenticate(self.other)
        self.assertIn(self.client.patch(url, {"justification": "hijack"}).status_code, (403, 404))
        self.client.force_authenticate(self.requester)
        self.assertEqual(self.client.patch(url, {"justification": "updated"}).status_code, 200)

    def test_approval_creates_permission_and_request_cannot_be_edited_after(self):
        access_request = AccessRequest.objects.create(
            organization=self.org,
            dataset=self.dataset,
            requested_by=self.requester,
            justification="job",
        )
        self.client.force_authenticate(self.owner)
        response = self.client.post(f"/api/governance/access-requests/{access_request.pk}/approve/")
        self.assertEqual(response.status_code, 200)
        self.assertTrue(DatasetPermission.objects.filter(dataset=self.dataset, user=self.requester, can_read=True).exists())
        self.client.force_authenticate(self.requester)
        self.assertEqual(
            self.client.patch(f"/api/governance/access-requests/{access_request.pk}/", {"justification": "again"}).status_code,
            403,
        )


class UserPrivilegeTests(TestCase):
    def setUp(self):
        self.org, _ = make_organizations()
        self.manager = make_user("manager", self.org, "GOVERNANCE_MANAGER")
        self.target = make_user("target", self.org, "DATA_ANALYST")
        self.client = APIClient()
        self.client.force_authenticate(self.manager)

    def test_manager_cannot_escalate_to_superuser(self):
        response = self.client.patch(
            f"/api/users/{self.target.pk}/",
            {"is_superuser": True, "is_staff": True, "role": self.target.role_id},
        )
        self.assertEqual(response.status_code, 200)
        self.target.refresh_from_db()
        self.assertFalse(self.target.is_superuser)
        self.assertFalse(self.target.is_staff)

    def test_manager_cannot_assign_super_admin_role(self):
        from apps.accounts.models import Role

        response = self.client.patch(
            f"/api/users/{self.target.pk}/",
            {"role": Role.objects.get(code="SUPER_ADMIN").pk},
        )
        self.assertEqual(response.status_code, 400)

    def test_manager_cannot_create_super_admin(self):
        response = self.client.post(
            "/api/users/",
            {
                "username": "evil",
                "email": "evil@example.com",
                "full_name": "Evil",
                "password": "TestPass123!",
                "role_code": "SUPER_ADMIN",
            },
        )
        self.assertEqual(response.status_code, 400)


class UploadValidationTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.org, _ = make_organizations()
        self.engineer = make_user("engineer", self.org, "DATA_ENGINEER")
        self.source = make_csv_source(self.org, owner=self.engineer)
        self.client = APIClient()
        self.client.force_authenticate(self.engineer)

    def test_rejects_unsupported_extension(self):
        upload = SimpleUploadedFile("payload.exe", b"not a csv", content_type="application/octet-stream")
        response = self.client.post(f"/api/sources/datasources/{self.source.pk}/upload/", {"file": upload}, format="multipart")
        self.assertEqual(response.status_code, 400)

    def test_accepts_csv(self):
        upload = SimpleUploadedFile("more.csv", b"id,name\n4,Dana\n", content_type="text/csv")
        response = self.client.post(f"/api/sources/datasources/{self.source.pk}/upload/", {"file": upload}, format="multipart")
        self.assertEqual(response.status_code, 200)
        self.source.connection.refresh_from_db()
        self.assertEqual(self.source.connection.status, "UNTESTED")


class ConnectionTestUploadTests(MediaMixin, TestCase):
    def test_connection_test_endpoint_requires_source_org(self):
        org, other = make_organizations()
        manager = make_user("manager", org, "GOVERNANCE_MANAGER")
        other_admin = make_user("other", other, "SUPER_ADMIN", is_superuser=True, is_staff=True)
        source = make_csv_source(other, owner=other_admin)
        ConnectionTest.objects.create(connection=source.connection, success=False, message="fail")
        client = APIClient()
        client.force_authenticate(manager)
        response = client.get("/api/sources/connection-tests/")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["count"], 0)
