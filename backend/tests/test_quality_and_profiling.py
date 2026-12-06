from django.test import TestCase
from django.utils import timezone

from apps.quality.engine import evaluate_rule, validate_custom_sql
from apps.quality.models import QualityRule, QualityRun
from apps.profiling.models import DataProfile
from apps.profiling.services import profile_dataset
from tests.base import MediaMixin, make_csv_source, make_dataset, make_organizations, make_user


class QualityEngineTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.org, _ = make_organizations()
        self.user = make_user("engineer", self.org, "DATA_ENGINEER")
        content = (
            "id,name,amount,country_id\n"
            "1,Alice,10,1\n"
            "2,Bob,,2\n"
            "3,Alice,30,9\n"
            "1,Alice,10,1\n"
        )
        source = make_csv_source(self.org, owner=self.user, content=content)
        self.dataset = make_dataset(source, self.org, columns=["id", "name", "amount", "country_id"])
        lookup = make_csv_source(self.org, owner=self.user, name="Lookup", content="id,label\n1,US\n2,CA\n")
        self.lookup = make_dataset(lookup, self.org, name="lookup", columns=["id", "label"])

    def rule(self, rule_type, **kwargs):
        return QualityRule.objects.create(
            dataset=self.dataset,
            name=f"{rule_type} rule",
            rule_type=rule_type,
            threshold=90,
            **kwargs,
        )

    def test_not_null_rule_counts_failures(self):
        run = evaluate_rule(self.rule(QualityRule.NOT_NULL, column_name="amount"), self.user)
        self.assertEqual(run.total_rows, 4)
        self.assertEqual(run.failing_rows, 1)
        self.assertEqual(run.status, QualityRun.STATUS_FAILED)

    def test_duplicate_rows_rule(self):
        run = evaluate_rule(self.rule(QualityRule.DUPLICATE_ROWS), self.user)
        self.assertEqual(run.failing_rows, 1)
        self.assertLess(run.score, 100)

    def test_referential_integrity_rule(self):
        run = evaluate_rule(
            self.rule(
                QualityRule.REFERENTIAL_INTEGRITY,
                column_name="country_id",
                config={"references_dataset": self.lookup.pk, "references_column": "id"},
            ),
            self.user,
        )
        self.assertEqual(run.failing_rows, 1)
        self.assertEqual(run.total_rows, 4)

    def test_custom_sql_validation_rejects_writes(self):
        with self.assertRaises(ValueError):
            validate_custom_sql("DELETE FROM users")
        with self.assertRaises(ValueError):
            validate_custom_sql("SELECT 1; DROP TABLE users")
        self.assertTrue(validate_custom_sql("SELECT COUNT(*) FROM customers"))

    def test_rule_requires_valid_range_config(self):
        rule = self.rule(QualityRule.RANGE, column_name="amount", config={})
        with self.assertRaises(ValueError):
            evaluate_rule(rule, self.user)


class ProfilingFreshnessTests(MediaMixin, TestCase):
    def setUp(self):
        super().setUp()
        self.org, _ = make_organizations()
        self.user = make_user("engineer", self.org, "DATA_ENGINEER")

    def test_fresh_dataset_is_scored_fresh(self):
        now = timezone.now().isoformat()
        content = f"id,amount,event_time\n1,10,{now}\n2,20,{now}\n"
        source = make_csv_source(self.org, owner=self.user, content=content)
        dataset = make_dataset(
            source,
            self.org,
            columns=["id", "amount", "event_time"],
            freshness_column="event_time",
            freshness_threshold_hours=24,
        )
        profile = DataProfile.objects.create(dataset=dataset, profiled_by=self.user)
        profile_dataset(profile, self.user)
        profile.refresh_from_db()
        dataset.refresh_from_db()
        self.assertEqual(dataset.freshness_status, "FRESH")
        self.assertEqual(profile.freshness, 100.0)
        self.assertIsNotNone(dataset.last_data_at)
        self.assertEqual(profile.quality_score > 0, True)

    def test_stale_dataset_is_flagged(self):
        content = "id,amount,event_time\n1,10,2020-01-01\n2,20,2020-01-02\n"
        source = make_csv_source(self.org, owner=self.user, name="Stale", content=content)
        dataset = make_dataset(
            source,
            self.org,
            name="stale",
            columns=["id", "amount", "event_time"],
            freshness_column="event_time",
            freshness_threshold_hours=24,
        )
        profile = DataProfile.objects.create(dataset=dataset, profiled_by=self.user)
        profile_dataset(profile, self.user)
        dataset.refresh_from_db()
        self.assertEqual(dataset.freshness_status, "STALE")
        self.assertLess(profile.freshness, 100)

