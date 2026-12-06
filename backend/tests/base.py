import shutil
import tempfile

from django.core.files.base import ContentFile
from django.test import override_settings

from apps.accounts.models import Role, User
from apps.catalog.models import Dataset, DatasetColumn
from apps.organizations.models import Organization
from apps.sources.models import DataConnection, DataSource


def get_role(code, level=10):
    role, _ = Role.objects.get_or_create(code=code, defaults={"name": code.replace("_", " ").title(), "level": level})
    return role


def make_user(username, organization, role_code="DATA_ANALYST", **kwargs):
    user = User(username=username, organization=organization, role=get_role(role_code), email=f"{username}@example.com")
    for key, value in kwargs.items():
        setattr(user, key, value)
    user.set_password("TestPass123!")
    user.save()
    return user


def make_csv_source(organization, owner=None, name="Test CSV", content=None):
    source = DataSource.objects.create(
        organization=organization,
        name=name,
        source_type=DataSource.CSV,
        owner=owner,
    )
    connection = DataConnection.objects.create(data_source=source, status=DataConnection.STATUS_OK)
    payload = content or "id,name,amount,created_at\n1,Alice,10,2026-01-01\n2,Bob,,2026-01-02\n3,Alice,30,2026-01-03\n"
    connection.file.save("test.csv", ContentFile(payload.encode("utf-8")), save=True)
    return source


def make_dataset(source, organization, name="test", columns=None, **kwargs):
    dataset = Dataset.objects.create(
        organization=organization,
        data_source=source,
        name=name,
        table_name=name,
        **kwargs,
    )
    for position, column in enumerate(columns or ["id", "name", "amount", "created_at"], start=1):
        DatasetColumn.objects.create(dataset=dataset, name=column, ordinal_position=position)
    return dataset


class MediaMixin:
    def setUp(self):
        super().setUp()
        self.media_root = tempfile.mkdtemp()
        self.addCleanup(shutil.rmtree, self.media_root, True)
        self._media_override = override_settings(MEDIA_ROOT=self.media_root)
        self._media_override.enable()
        self.addCleanup(self._media_override.disable)


def make_organizations():
    first = Organization.objects.create(name="Acme", slug="acme")
    second = Organization.objects.create(name="Globex", slug="globex")
    return first, second
