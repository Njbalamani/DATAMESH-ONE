ROLES = [
    ("SUPER_ADMIN", "Super Administrator", "Unrestricted platform access", 100),
    ("GOVERNANCE_MANAGER", "Data Governance Manager", "Owns classification, access and retention policy", 90),
    ("DATA_ENGINEER", "Data Engineer", "Builds pipelines, transformations and catalogues datasets", 80),
    ("DATA_ANALYST", "Data Analyst", "Explores data, profiles and quality reports", 60),
    ("DATABASE_ADMIN", "Database Administrator", "Manages connections and infrastructure", 70),
    ("DATA_OWNER", "Data Owner", "Owns assigned datasets and approves access", 65),
    ("AUDITOR", "Auditor", "Read-only audit and compliance view", 50),
    ("READ_ONLY", "Read-only User", "Read-only access to authorized datasets", 10),
]

PERMISSIONS = [
    ("source.manage", "Manage data sources"),
    ("dataset.manage", "Manage catalogue datasets"),
    ("profile.run", "Run data profiling"),
    ("quality.manage", "Manage quality rules"),
    ("lineage.view", "View lineage graphs"),
    ("pipeline.manage", "Manage pipelines"),
    ("governance.manage", "Manage governance policies"),
    ("access.approve", "Approve access requests"),
    ("audit.view", "View audit logs"),
    ("analytics.view", "View analytics"),
]

ROLE_PERMISSIONS = {
    "SUPER_ADMIN": [code for code, _ in PERMISSIONS],
    "GOVERNANCE_MANAGER": ["dataset.manage", "quality.manage", "lineage.view", "governance.manage", "access.approve", "audit.view", "analytics.view"],
    "DATA_ENGINEER": ["source.manage", "dataset.manage", "profile.run", "quality.manage", "lineage.view", "pipeline.manage", "analytics.view"],
    "DATA_ANALYST": ["profile.run", "lineage.view", "analytics.view"],
    "DATABASE_ADMIN": ["source.manage", "dataset.manage", "profile.run", "lineage.view", "audit.view"],
    "DATA_OWNER": ["dataset.manage", "lineage.view", "access.approve", "analytics.view"],
    "AUDITOR": ["audit.view", "lineage.view", "analytics.view"],
    "READ_ONLY": ["lineage.view", "analytics.view"],
}


def seed_roles_and_permissions(sender, **kwargs):
    if getattr(sender, "name", None) != "apps.accounts":
        return
    from .models import Permission, Role, RolePermission

    for code, name, description, level in ROLES:
        Role.objects.update_or_create(code=code, defaults={"name": name, "description": description, "level": level})
    for code, name in PERMISSIONS:
        Permission.objects.update_or_create(code=code, defaults={"name": name})
    for role_code, codes in ROLE_PERMISSIONS.items():
        role = Role.objects.filter(code=role_code).first()
        if not role:
            continue
        for perm_code in codes:
            perm = Permission.objects.filter(code=perm_code).first()
            if perm:
                RolePermission.objects.get_or_create(role=role, permission=perm)
