"""
Relationship graph — warm-intro discovery.

We use networkx because the graph is tiny (thousands of nodes at most) and
readability matters more than raw performance. For larger scale this would
be replaced by a property graph store (Neo4j / Neptune) with the same API.

Edge strength is a *conductance*, not a cost — a stronger edge makes a
shorter "path". We convert strength → distance via `-log(strength)` so that
networkx shortest-path naturally finds the highest-product-strength path.
"""

from __future__ import annotations

import math
from typing import Iterable

import networkx as nx

from src.schemas import Person, Relationship


def build_graph(
    persons: Iterable[Person],
    relationships: Iterable[Relationship],
) -> nx.Graph:
    g = nx.Graph()
    for p in persons:
        g.add_node(
            p.person_id,
            name=p.name,
            is_advisor=p.is_advisor,
            company=p.company,
        )
    for r in relationships:
        # if multiple edges exist, keep the strongest
        strength = r.strength
        if g.has_edge(r.source_id, r.target_id):
            strength = max(strength, g[r.source_id][r.target_id]["strength"])
        g.add_edge(
            r.source_id,
            r.target_id,
            strength=strength,
            distance=-math.log(max(strength, 1e-6)),
            relationship_type=r.relationship_type,
            context=r.context,
        )
    return g


def find_warm_intro(
    graph: nx.Graph,
    lead_id: str,
    max_hops: int = 2,
) -> tuple[list[str], float, str] | None:
    """
    Find the best warm-intro path from any advisor to `lead_id`.

    Returns:
        (path, product_strength, first_hop_advisor_id) or None if no path
        within `max_hops` hops.

    Design choice:
        We return the path that *maximizes the product of edge strengths*,
        i.e. the most trustworthy chain. This is equivalent to minimizing
        the sum of -log(strength), which is what Dijkstra computes using
        the `distance` edge weight we set in `build_graph`.
    """
    if lead_id not in graph:
        return None

    advisor_ids = [n for n, d in graph.nodes(data=True) if d.get("is_advisor")]
    best: tuple[list[str], float, str] | None = None

    for adv_id in advisor_ids:
        try:
            path = nx.shortest_path(
                graph, source=adv_id, target=lead_id, weight="distance"
            )
        except nx.NetworkXNoPath:
            continue
        if len(path) - 1 > max_hops:
            continue

        # product of edge strengths along the path
        strength = 1.0
        for u, v in zip(path[:-1], path[1:]):
            strength *= graph[u][v]["strength"]

        if best is None or strength > best[1]:
            best = (path, strength, adv_id)

    return best


def recommend_advisor(
    graph: nx.Graph,
    lead_id: str,
) -> str | None:
    """
    Simple advisor assignment: the advisor on the strongest warm-intro path.
    Falls back to None (round-robin handled upstream).
    """
    intro = find_warm_intro(graph, lead_id, max_hops=3)
    return intro[2] if intro else None
