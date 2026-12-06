import random
from datetime import timedelta
from pathlib import Path

import numpy as np
import pandas as pd
from django.conf import settings
from django.core.files import File
from django.core.management.base import BaseCommand
from django.db import transaction
from django.utils import timezone
from sqlalchemy import text

from apps.accounts.models import Role, User
from apps.alerts.monitoring import run_monitoring_checks
from apps.audit.models import AuditLog
from apps.catalog.models import Dataset, DatasetTag
from apps.governance.models import (
    AccessRequest,
    DataClassification,
    DatasetClassification,
    DatasetPermission,
    RetentionPolicy,
)
from apps.organizations.models import Organization
from apps.pipelines.engine import execute_pipeline, get_managed_source
from apps.pipelines.models import Pipeline, PipelineExecution
from apps.profiling.models import DataProfile
from apps.profiling.services import profile_dataset
from apps.quality.engine import evaluate_rule
from apps.quality.models import QualityRule
from apps.sources.models import ConnectionTest, DataConnection, DataSource
from services.connectors import get_connector
from services.discovery import discover_source
from services.lineage import sync_all_lineage

DEMO_USERS = [
    ("admin", "SUPER_ADMIN", "Alex Admin", "admin@acme.example"),
    ("governance", "GOVERNANCE_MANAGER", "Grace Governance", "governance@acme.example"),
    ("engineer", "DATA_ENGINEER", "Evan Engineer", "engineer@acme.example"),
    ("analyst", "DATA_ANALYST", "Ava Analyst", "analyst@acme.example"),
    ("dba", "DATABASE_ADMIN", "Dana DBA", "dba@acme.example"),
    ("owner", "DATA_OWNER", "Olivia Owner", "owner@acme.example"),
    ("auditor", "AUDITOR", "Aaron Auditor", "auditor@acme.example"),
    ("viewer", "READ_ONLY", "Vera Viewer", "viewer@acme.example"),
]


class Command(BaseCommand):
    help = "Seed DataMesh One with a realistic demo organization, users, sources, datasets, profiles, rules and pipelines."

    def add_arguments(self, parser):
        parser.add_argument("--skip-profiles", action="store_true", help="Skip running data profiles")
        parser.add_argument("--skip-quality", action="store_true", help="Skip running quality rules")
        parser.add_argument("--skip-pipeline", action="store_true", help="Skip running the demo pipeline")

    def handle(self, *args, **options):
        rng = np.random.default_rng(2026)
        random.seed(2026)

        org, _ = Organization.objects.update_or_create(
            slug="acme-data",
            defaults={
                "name": "Acme Data Corp",
                "description": "Demo retail organization used to showcase DataMesh One.",
                "industry": "Retail",
                "is_active": True,
            },
        )
        users = self._seed_users(org)
        admin = users["admin"]

        source = self._seed_database_source(org, admin)
        self._seed_database(rng, source)
        Dataset.objects.filter(data_source=source).exclude(schema_name="dm_demo").delete()
        self._test_source(source, admin)
        summary = discover_source(source, user=admin)
        self.stdout.write(f"Discovered {summary['total']} datasets from Demo Commerce DB ({len(summary['errors'])} errors).")
        self._annotate_datasets(source, users)

        csv_source = self._seed_csv_source(org, admin, rng)
        self._test_source(csv_source, admin)
        csv_summary = discover_source(csv_source, user=admin)
        self.stdout.write(f"Discovered {csv_summary['total']} file dataset(s).")

        datasets = {d.table_name: d for d in Dataset.objects.filter(data_source=source)}
        feedback_dataset = Dataset.objects.filter(data_source=csv_source).first()

        if not options["skip_profiles"]:
            self._seed_profiles(admin, [datasets[k] for k in ("customers", "orders", "invoices", "products") if k in datasets])
            if feedback_dataset:
                self._seed_profiles(admin, [feedback_dataset])
            self.stdout.write("Profiles completed.")

        rules = self._seed_quality_rules(datasets, feedback_dataset, admin)
        if not options["skip_quality"]:
            self._run_quality_rules(rules)
            self.stdout.write(f"Evaluated {len(rules)} quality rules.")

        if not options["skip_pipeline"] and "orders" in datasets:
            self._seed_pipeline(org, admin, datasets["orders"])

        sync_all_lineage(org)
        self._seed_governance(org, users, datasets)
        alerts = run_monitoring_checks()
        self._write_audit(admin, "seed", "/management/seed_demo", {"organization": org.slug})
        self.stdout.write(self.style.SUCCESS(f"Seed complete. Alerts created: {alerts['created']}, resolved: {alerts['resolved']}."))
        self.stdout.write(
            "Demo logins (password %s): %s"
            % (settings.DEMO_PASSWORD, ", ".join(u[0] for u in DEMO_USERS))
        )

    def _seed_users(self, org):
        users = {}
        for username, role_code, full_name, email in DEMO_USERS:
            role = Role.objects.get(code=role_code)
            user, _ = User.objects.get_or_create(username=username, defaults={"email": email})
            user.email = email
            user.full_name = full_name
            user.organization = org
            user.role = role
            user.is_active = True
            user.is_staff = role_code == "SUPER_ADMIN"
            user.is_superuser = role_code == "SUPER_ADMIN"
            user.set_password(settings.DEMO_PASSWORD)
            user.save()
            users[username] = user
        return users

    def _seed_database_source(self, org, admin):
        source, _ = DataSource.objects.update_or_create(
            organization=org,
            name="Demo Commerce DB",
            defaults={
                "source_type": DataSource.POSTGRES,
                "description": "PostgreSQL commerce database with customers, products, orders and invoices.",
                "owner": admin,
                "created_by": admin,
                "is_active": True,
            },
        )
        connection, _ = DataConnection.objects.get_or_create(data_source=source)
        connection.host = settings.DB_HOST
        connection.port = int(settings.DB_PORT)
        connection.database_name = settings.DB_NAME
        connection.username = settings.DB_USER
        connection.default_schema = "dm_demo"
        connection.ssl_mode = "prefer"
        if settings.DB_PASSWORD:
            connection.set_password(settings.DB_PASSWORD)
        connection.save()
        return source

    def _seed_database(self, rng, source):
        today = timezone.now().date()
        n_customers, n_products, n_orders, n_invoices = 240, 36, 1500, 1400

        first_names = ["Ava", "Liam", "Noah", "Emma", "Mia", "Ethan", "Sophia", "Mason", "Isla", "Lucas"]
        last_names = ["Smith", "Johnson", "Patel", "Garcia", "Chen", "Khan", "Muller", "Rossi", "Kim", "Okafor"]
        cities = [("New York", "USA"), ("London", "UK"), ("Toronto", "Canada"), ("Berlin", "Germany"), ("Sydney", "Australia")]
        tiers = ["Bronze", "Silver", "Gold", "Platinum"]

        customer_ids = np.arange(1, n_customers + 1)
        customer_rows = []
        for i in customer_ids:
            first = first_names[i % len(first_names)]
            last = last_names[(i * 7) % len(last_names)]
            city, country = cities[i % len(cities)]
            customer_rows.append(
                {
                    "customer_id": int(i),
                    "full_name": f"{first} {last}",
                    "email": f"{first.lower()}.{last.lower()}{i}@acme-mail.com",
                    "phone": f"+1-555-{rng.integers(1000, 9999)}",
                    "city": city,
                    "country": country,
                    "signup_date": today - timedelta(days=int(rng.integers(0, 900))),
                    "loyalty_tier": tiers[int(rng.integers(0, len(tiers)))],
                }
            )
        customers = pd.DataFrame(customer_rows)
        null_email_idx = rng.choice(customers.index, 8, replace=False)
        customers.loc[null_email_idx, "email"] = None
        customers.loc[customers.index[10:14], "email"] = customers.loc[customers.index[0:4], "email"].values
        customers.loc[rng.choice(customers.index, 14, replace=False), "phone"] = None

        categories = ["Electronics", "Home", "Sports", "Books", "Beauty"]
        products = pd.DataFrame(
            {
                "product_id": np.arange(1, n_products + 1),
                "name": [f"Product-{i}" for i in range(1, n_products + 1)],
                "category": [categories[i % len(categories)] for i in range(n_products)],
                "unit_price": np.round(rng.uniform(5, 500, n_products), 2),
                "is_active": rng.random(n_products) > 0.1,
            }
        )

        statuses = ["completed", "shipped", "pending", "processing", "cancelled"]
        status_weights = [0.5, 0.2, 0.12, 0.1, 0.08]
        order_rows = []
        for order_id in range(1, n_orders + 1):
            product = products.iloc[int(rng.integers(0, n_products))]
            quantity = int(rng.integers(1, 8))
            discount = float(rng.choice([0, 0, 5, 10, 15, 20]))
            unit_price = float(product["unit_price"])
            total = round(quantity * unit_price * (1 - discount / 100), 2)
            order_rows.append(
                {
                    "order_id": order_id,
                    "customer_id": int(rng.integers(1, n_customers + 1)),
                    "product_id": int(product["product_id"]),
                    "quantity": quantity,
                    "unit_price": unit_price,
                    "discount": discount,
                    "order_date": today - timedelta(days=int(rng.integers(0, 400))),
                    "status": random.choices(statuses, weights=status_weights)[0],
                    "total_amount": total,
                }
            )
        orders = pd.DataFrame(order_rows)
        orders.loc[rng.choice(orders.index, 8, replace=False), "quantity"] = 0
        orders.loc[rng.choice(orders.index, 8, replace=False), "quantity"] = 60
        orders.loc[rng.choice(orders.index, 6, replace=False), "status"] = None

        invoice_orders = orders.sample(n=min(n_invoices, len(orders)), random_state=7)
        invoice_rows = []
        for idx, (_, order) in enumerate(invoice_orders.iterrows(), start=1):
            issued = order["order_date"] + timedelta(days=int(rng.integers(1, 5)))
            paid = bool(rng.random() < 0.82)
            invoice_rows.append(
                {
                    "invoice_id": idx,
                    "order_id": int(order["order_id"]),
                    "issued_date": issued,
                    "due_date": issued + timedelta(days=30),
                    "amount": float(order["total_amount"]),
                    "paid": paid,
                    "paid_date": issued + timedelta(days=int(rng.integers(1, 30))) if paid else None,
                }
            )
        invoices = pd.DataFrame(invoice_rows)

        connector = get_connector(source)
        engine = connector.engine()
        with engine.begin() as connection:
            connection.execute(text("DROP SCHEMA IF EXISTS dm_demo CASCADE"))
            connection.execute(text("CREATE SCHEMA dm_demo"))
            connection.execute(text("CREATE SCHEMA IF NOT EXISTS dm_managed"))
            connection.execute(
                text(
                    """
                    CREATE TABLE dm_demo.customers (
                        customer_id BIGINT PRIMARY KEY,
                        full_name TEXT,
                        email TEXT,
                        phone TEXT,
                        city TEXT,
                        country TEXT,
                        signup_date DATE,
                        loyalty_tier TEXT
                    );
                    CREATE TABLE dm_demo.products (
                        product_id BIGINT PRIMARY KEY,
                        name TEXT,
                        category TEXT,
                        unit_price NUMERIC(10,2),
                        is_active BOOLEAN
                    );
                    CREATE TABLE dm_demo.orders (
                        order_id BIGINT PRIMARY KEY,
                        customer_id BIGINT REFERENCES dm_demo.customers(customer_id),
                        product_id BIGINT REFERENCES dm_demo.products(product_id),
                        quantity INTEGER,
                        unit_price NUMERIC(10,2),
                        discount NUMERIC(5,2),
                        order_date DATE,
                        status TEXT,
                        total_amount NUMERIC(12,2)
                    );
                    CREATE TABLE dm_demo.invoices (
                        invoice_id BIGINT PRIMARY KEY,
                        order_id BIGINT REFERENCES dm_demo.orders(order_id),
                        issued_date DATE,
                        due_date DATE,
                        amount NUMERIC(12,2),
                        paid BOOLEAN,
                        paid_date DATE
                    );
                    """
                )
            )
        customers.to_sql("customers", engine, schema="dm_demo", if_exists="append", index=False, method="multi", chunksize=500)
        products.to_sql("products", engine, schema="dm_demo", if_exists="append", index=False, method="multi", chunksize=500)
        orders.to_sql("orders", engine, schema="dm_demo", if_exists="append", index=False, method="multi", chunksize=500)
        invoices.to_sql("invoices", engine, schema="dm_demo", if_exists="append", index=False, method="multi", chunksize=500)

    def _seed_csv_source(self, org, admin, rng):
        media_dir = Path(settings.MEDIA_ROOT) / "demo"
        media_dir.mkdir(parents=True, exist_ok=True)
        path = media_dir / "customer_feedback.csv"
        channels = ["email", "web", "phone", "store"]
        rows = []
        for feedback_id in range(1, 321):
            rating = int(rng.integers(1, 6))
            rows.append(
                {
                    "feedback_id": feedback_id,
                    "customer_id": int(rng.integers(1, 241)),
                    "rating": rating if rng.random() > 0.05 else None,
                    "comment": random.choice(
                        ["Great service", "Fast delivery", "Product quality issue", "Would buy again", None]
                    ),
                    "channel": random.choice(channels),
                    "submitted_at": (timezone.now() - timedelta(days=int(rng.integers(0, 180)))).isoformat(),
                }
            )
        frame = pd.DataFrame(rows)
        frame.loc[rng.choice(frame.index, 6, replace=False), "rating"] = 7
        frame.to_csv(path, index=False)

        source, _ = DataSource.objects.update_or_create(
            organization=org,
            name="Customer Feedback CSV",
            defaults={
                "source_type": DataSource.CSV,
                "description": "Customer satisfaction survey export.",
                "owner": admin,
                "created_by": admin,
                "is_active": True,
            },
        )
        connection, _ = DataConnection.objects.get_or_create(data_source=source)
        connection.file.name = "demo/customer_feedback.csv"
        connection.save()
        return source

    def _test_source(self, source, admin):
        connection = source.connection
        try:
            success, message, latency = get_connector(source).test()
        except Exception as exc:
            success, message, latency = False, str(exc)[:500], None
        connection.status = DataConnection.STATUS_OK if success else DataConnection.STATUS_FAILED
        connection.last_tested_at = timezone.now()
        connection.last_test_message = message
        connection.save()
        ConnectionTest.objects.create(
            connection=connection, success=success, message=message, latency_ms=latency, tested_by=admin
        )
        return success

    def _annotate_datasets(self, source, users):
        metadata = {
            "customers": ("CUSTOMER", "Customer master data including contact details and loyalty tier.", "owner", ["pii", "customer"]),
            "products": ("PRODUCT", "Product catalogue with pricing and category.", "owner", ["product"]),
            "orders": ("SALES", "Order transactions with quantity, pricing and fulfilment status.", "owner", ["sales", "finance"]),
            "invoices": ("FINANCE", "Customer invoices and payment tracking.", "governance", ["finance"]),
        }
        for dataset in source.datasets.all():
            table = dataset.table_name
            if table in metadata:
                domain, description, owner_key, tags = metadata[table]
                dataset.domain = domain
                dataset.description = description
                dataset.owner = users[owner_key]
                dataset.save()
                for tag in tags:
                    DatasetTag.objects.get_or_create(dataset=dataset, tag=tag)

    def _seed_profiles(self, user, datasets):
        for dataset in datasets:
            profile = DataProfile.objects.create(dataset=dataset, profiled_by=user)
            try:
                profile_dataset(profile, user=user)
            except Exception as exc:
                self.stderr.write(f"Profile failed for {dataset.name}: {exc}")

    def _seed_quality_rules(self, datasets, feedback_dataset, admin):
        rules = []

        def add(dataset, name, rule_type, column="", config=None, severity="MEDIUM", threshold=95.0):
            rule, _ = QualityRule.objects.update_or_create(
                dataset=dataset,
                name=name,
                defaults={
                    "rule_type": rule_type,
                    "column_name": column,
                    "config": config or {},
                    "severity": severity,
                    "threshold": threshold,
                    "is_active": True,
                    "created_by": admin,
                },
            )
            rules.append(rule)

        if "customers" in datasets:
            customers = datasets["customers"]
            add(customers, "Customer email present", QualityRule.NOT_NULL, "email", severity="HIGH", threshold=98)
            add(customers, "Customer email unique", QualityRule.UNIQUE, "email", severity="HIGH", threshold=99)
            add(
                customers,
                "Customer email format",
                QualityRule.REGEX,
                "email",
                {"pattern": r"^[^@\s]+@[^@\s]+\.[^@\s]+$"},
                "MEDIUM",
                98,
            )
            add(customers, "Customer phone present", QualityRule.NOT_NULL, "phone", severity="LOW", threshold=90)
        if "orders" in datasets:
            orders = datasets["orders"]
            add(orders, "Order quantity range", QualityRule.RANGE, "quantity", {"min": 1, "max": 50}, "HIGH", 95)
            add(
                orders,
                "Order status domain",
                QualityRule.ALLOWED_VALUES,
                "status",
                {"values": ["completed", "shipped", "pending", "processing"]},
                "MEDIUM",
                95,
            )
            add(orders, "Order volume", QualityRule.ROW_COUNT, "", {"min": 100}, "MEDIUM", 100)
        if "invoices" in datasets:
            add(datasets["invoices"], "Invoice amount non-negative", QualityRule.RANGE, "amount", {"min": 0}, "HIGH", 100)
        if feedback_dataset:
            add(feedback_dataset, "Feedback rating range", QualityRule.RANGE, "rating", {"min": 1, "max": 5}, "HIGH", 95)
        return rules

    def _run_quality_rules(self, rules):
        for rule in rules:
            try:
                evaluate_rule(rule)
            except Exception as exc:
                self.stderr.write(f"Quality rule failed to run {rule.name}: {exc}")

    def _seed_pipeline(self, org, admin, orders):
        get_managed_source(org)
        pipeline, _ = Pipeline.objects.update_or_create(
            organization=org,
            name="Orders to Managed Summary",
            defaults={
                "description": "Curated completed and shipped orders with tax-inclusive revenue.",
                "source_dataset": orders,
                "output_table": "order_summary",
                "transformations": [
                    {"type": "filter", "column": "status", "op": "in", "value": ["completed", "shipped"]},
                    {
                        "type": "select_columns",
                        "columns": [
                            "order_id",
                            "customer_id",
                            "product_id",
                            "quantity",
                            "total_amount",
                            "order_date",
                            "status",
                        ],
                    },
                    {"type": "derive", "name": "revenue_with_tax", "expression": "total_amount * 1.08"},
                ],
                "schedule": "0 2 * * *",
                "is_active": True,
                "created_by": admin,
            },
        )
        execution = PipelineExecution.objects.create(
            pipeline=pipeline, trigger=PipelineExecution.TRIGGER_MANUAL, executed_by=admin
        )
        try:
            execute_pipeline(execution, user=admin)
            self.stdout.write(f"Pipeline executed: {execution.rows_written} rows written.")
        except Exception as exc:
            self.stderr.write(f"Pipeline failed: {exc}")

    def _seed_governance(self, org, users, datasets):
        levels = [
            ("Public", 1, "#22c55e"),
            ("Internal", 2, "#0ea5e9"),
            ("Confidential", 3, "#f59e0b"),
            ("Restricted", 4, "#ef4444"),
        ]
        classifications = {}
        for name, level, color in levels:
            classification, _ = DataClassification.objects.update_or_create(
                organization=org,
                name=name,
                defaults={"level": level, "color": color, "description": f"{name} data classification"},
            )
            classifications[name] = classification

        if "customers" in datasets:
            DatasetClassification.objects.update_or_create(
                dataset=datasets["customers"],
                defaults={
                    "classification": classifications["Confidential"],
                    "reason": "Contains customer contact information and PII.",
                    "assigned_by": users["governance"],
                },
            )
            AccessRequest.objects.get_or_create(
                organization=org,
                dataset=datasets["customers"],
                requested_by=users["viewer"],
                status=AccessRequest.STATUS_PENDING,
                defaults={"justification": "Need customer segmentation for the loyalty campaign.", "requested_access": "READ"},
            )
            DatasetPermission.objects.update_or_create(
                dataset=datasets["customers"],
                user=users["analyst"],
                defaults={"can_read": True, "can_write": False, "granted_by": users["owner"]},
            )
        if "invoices" in datasets:
            RetentionPolicy.objects.update_or_create(
                organization=org,
                dataset=datasets["invoices"],
                defaults={
                    "retention_days": 365,
                    "action": RetentionPolicy.ACTION_ARCHIVE,
                    "date_column": "issued_date",
                    "is_active": True,
                    "created_by": users["governance"],
                },
            )

    def _write_audit(self, user, action, path, metadata):
        AuditLog.objects.create(
            organization=user.organization,
            user=user,
            action=action,
            resource_type="demo",
            resource_id="",
            method="POST",
            path=path,
            status_code=201,
            ip_address="127.0.0.1",
            user_agent="seed_demo",
            metadata=metadata,
        )
