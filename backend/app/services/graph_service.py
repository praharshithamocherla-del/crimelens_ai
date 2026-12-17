import math
from typing import Any, Dict, List
import networkx as nx

from app.models import Case, EvidenceFile, ExtractedEntity


def build_case_evidence_graph(
    case: Case,
    evidence_files: List[EvidenceFile],
    entities: List[ExtractedEntity],
) -> Dict[str, Any]:
    """Construct a NetworkX entity-evidence graph and project it to React Flow nodes & edges."""
    G = nx.Graph()
    case_node_id = f"case-{case.id}"
    G.add_node(
        case_node_id,
        kind="CASE",
        label=f"{case.case_number}: {case.title[:42]}",
        subtitle=case.crime_type,
        citations=[f"Case File {case.case_number} ({case.incident_date})"],
        documents=[ef.filename for ef in evidence_files],
    )

    file_map = {ef.id: ef for ef in evidence_files}
    for ef in evidence_files:
        f_node_id = f"file-{ef.id}"
        G.add_node(
            f_node_id,
            kind="EVIDENCE",
            entity_type=ef.file_type,
            label=ef.filename,
            subtitle=ef.file_type.replace("_", " "),
            citations=[f"{ef.filename} ({ef.page_count} page(s))"],
            documents=[ef.filename],
        )
        G.add_edge(case_node_id, f_node_id, relation="CONTAINS_EVIDENCE")

    # Group normalized entities to merge duplicates across multiple evidence files
    entity_groups: Dict[tuple[str, str], Dict[str, Any]] = {}
    for ent in entities:
        # Skip noisy timestamps in visual graph to keep entity graph crisp (Timeline handles timestamps)
        if ent.entity_type == "DATETIME":
            continue
        key = (ent.entity_type, ent.normalized_value)
        if key not in entity_groups:
            entity_groups[key] = {
                "entity_type": ent.entity_type,
                "label": ent.value,
                "citations": [],
                "documents": [],
                "snippets": [],
                "file_ids": set(),
            }
        grp = entity_groups[key]
        if ent.source_ref not in grp["citations"]:
            grp["citations"].append(ent.source_ref)
        ef = file_map.get(ent.evidence_file_id)
        if ef and ef.filename not in grp["documents"]:
            grp["documents"].append(ef.filename)
        if ent.context_snippet and ent.context_snippet not in grp["snippets"]:
            grp["snippets"].append(ent.context_snippet)
        grp["file_ids"].add(ent.evidence_file_id)

    for idx, ((etype, _), grp) in enumerate(entity_groups.items()):
        e_node_id = f"ent-{etype.lower()}-{idx}"
        G.add_node(
            e_node_id,
            kind="ENTITY",
            entity_type=etype,
            label=grp["label"],
            subtitle=etype,
            citations=grp["citations"],
            documents=grp["documents"],
            snippets=grp["snippets"][:4],
        )
        for fid in grp["file_ids"]:
            f_node_id = f"file-{fid}"
            if G.has_node(f_node_id):
                G.add_edge(e_node_id, f_node_id, relation="MENTIONED_IN")

    # Link entities that co-occur in the same evidence file (e.g., PERSON <-> VEHICLE/WEAPON/LOCATION)
    ent_nodes = [n for n, d in G.nodes(data=True) if d.get("kind") == "ENTITY"]
    for i in range(len(ent_nodes)):
        for j in range(i + 1, len(ent_nodes)):
            n1, n2 = ent_nodes[i], ent_nodes[j]
            if G.nodes[n1]["entity_type"] == G.nodes[n2]["entity_type"]:
                continue
            shared_files = set(G.neighbors(n1)) & set(G.neighbors(n2))
            if shared_files:
                G.add_edge(n1, n2, relation="CO_OCCURS")

    # Deterministic radial-layered layout grouped by category for clean readability
    positions: Dict[str, Dict[str, float]] = {}
    positions[case_node_id] = {"x": 480.0, "y": 300.0}

    file_nodes = [n for n, d in G.nodes(data=True) if d.get("kind") == "EVIDENCE"]
    for i, fn in enumerate(file_nodes):
        angle = (2 * math.pi * i) / max(1, len(file_nodes))
        positions[fn] = {
            "x": round(480.0 + 220.0 * math.cos(angle), 1),
            "y": round(300.0 + 170.0 * math.sin(angle), 1),
        }

    for i, en in enumerate(ent_nodes):
        angle = (2 * math.pi * i) / max(1, len(ent_nodes)) + 0.22
        ring_x = 420.0 + (40.0 if i % 2 == 0 else 0.0)
        ring_y = 310.0 + (40.0 if i % 2 == 0 else 0.0)
        positions[en] = {
            "x": round(480.0 + ring_x * math.cos(angle), 1),
            "y": round(300.0 + ring_y * math.sin(angle), 1),
        }

    centrality = nx.degree_centrality(G) if G.number_of_nodes() > 1 else {case_node_id: 1.0}

    rf_nodes: List[Dict[str, Any]] = []
    for node_id, data in G.nodes(data=True):
        rf_nodes.append(
            {
                "id": node_id,
                "type": "default",
                "position": positions.get(node_id, {"x": 0.0, "y": 0.0}),
                "data": {
                    "label": data["label"],
                    "kind": data["kind"],
                    "entity_type": data.get("entity_type", "CASE"),
                    "subtitle": data.get("subtitle", ""),
                    "citations": data.get("citations", []),
                    "documents": data.get("documents", []),
                    "snippets": data.get("snippets", []),
                    "degree": G.degree(node_id),
                    "centrality": round(centrality.get(node_id, 0.0), 3),
                },
            }
        )

    rf_edges: List[Dict[str, Any]] = []
    for idx, (u, v, edata) in enumerate(G.edges(data=True)):
        rel = edata.get("relation", "RELATED")
        rf_edges.append(
            {
                "id": f"edge-{idx}-{u}-{v}",
                "source": u,
                "target": v,
                "label": rel.replace("_", " ").title(),
                "animated": rel == "CO_OCCURS",
                "data": {"relation": rel},
            }
        )

    stats = {
        "total_nodes": G.number_of_nodes(),
        "total_edges": G.number_of_edges(),
        "evidence_nodes": len(file_nodes),
        "entity_nodes": len(ent_nodes),
    }
    return {"nodes": rf_nodes, "edges": rf_edges, "stats": stats}
