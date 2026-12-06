from apps.catalog.models import Dataset
from apps.lineage.models import LineageEdge, LineageNode
from services.connectors import get_connector


def ensure_dataset_node(dataset):
    node, _ = LineageNode.objects.get_or_create(
        dataset=dataset,
        node_type=LineageNode.DATASET,
        defaults={
            "organization": dataset.organization,
            "name": dataset.name,
            "metadata": {"schema": dataset.schema_name, "table": dataset.table_name},
        },
    )
    return node


def ensure_pipeline_node(pipeline):
    node, _ = LineageNode.objects.get_or_create(
        pipeline=pipeline,
        node_type=LineageNode.PIPELINE,
        defaults={"organization": pipeline.organization, "name": pipeline.name},
    )
    return node


def add_dataset_edge(source_node, target_node, edge_type, metadata=None, user=None, description=""):
    edge, _ = LineageEdge.objects.get_or_create(
        source=source_node,
        target=target_node,
        edge_type=edge_type,
        defaults={
            "organization": source_node.organization,
            "metadata": metadata or {},
            "created_by": user,
            "description": description,
        },
    )
    return edge


def sync_foreign_key_lineage(dataset, connector=None):
    if not dataset.table_name:
        return 0
    connector = connector or get_connector(dataset.data_source)
    try:
        foreign_keys = connector.get_foreign_keys(dataset.table_name, dataset.schema_name)
    except Exception:
        return 0
    created = 0
    target_node = ensure_dataset_node(dataset)
    for fk in foreign_keys:
        referenced = Dataset.objects.filter(
            data_source=dataset.data_source,
            schema_name=fk.get("references_schema") or "",
            table_name=fk.get("references_table") or "",
        ).first()
        if not referenced:
            continue
        source_node = ensure_dataset_node(referenced)
        edge, was_created = LineageEdge.objects.get_or_create(
            source=source_node,
            target=target_node,
            edge_type=LineageEdge.FOREIGN_KEY,
            defaults={
                "organization": dataset.organization,
                "description": "Foreign key relationship",
                "metadata": {"columns": []},
            },
        )
        columns = edge.metadata.get("columns", [])
        mapping = {"column": fk.get("column"), "references_column": fk.get("references_column")}
        if mapping not in columns:
            columns.append(mapping)
            edge.metadata = {**edge.metadata, "columns": columns}
            edge.save(update_fields=["metadata"])
        if was_created:
            created += 1
    return created


def sync_all_lineage(organization=None):
    queryset = Dataset.objects.select_related("organization", "data_source").filter(is_active=True)
    if organization is not None:
        queryset = queryset.filter(organization=organization)
    total = 0
    for dataset in queryset:
        total += sync_foreign_key_lineage(dataset)
    return total


def graph_for_dataset(dataset, depth=2):
    start = LineageNode.objects.filter(dataset=dataset).first()
    if not start:
        return {"nodes": [], "edges": []}
    nodes = {start.id: start}
    edges = {}
    frontier = {start.id}
    for _ in range(max(int(depth), 1)):
        if not frontier:
            break
        outgoing = LineageEdge.objects.filter(source_id__in=frontier).select_related("source", "target")
        incoming = LineageEdge.objects.filter(target_id__in=frontier).select_related("source", "target")
        next_frontier = set()
        for edge in list(outgoing) + list(incoming):
            edges[edge.id] = edge
            for node in (edge.source, edge.target):
                if node.id not in nodes:
                    nodes[node.id] = node
                    next_frontier.add(node.id)
        frontier = next_frontier

    node_payload = [
        {
            "id": node.id,
            "type": node.node_type,
            "label": node.name,
            "dataset_id": node.dataset_id,
            "pipeline_id": node.pipeline_id,
            "metadata": node.metadata,
        }
        for node in nodes.values()
    ]
    edge_payload = [
        {
            "id": edge.id,
            "source": edge.source_id,
            "target": edge.target_id,
            "type": edge.edge_type,
            "label": edge.description or edge.edge_type.title(),
            "metadata": edge.metadata,
        }
        for edge in edges.values()
    ]
    return {"nodes": node_payload, "edges": edge_payload}
