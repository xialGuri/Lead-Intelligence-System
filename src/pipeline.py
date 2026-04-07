"""
End-to-end orchestration:
    Raw Event → Signal → Feature → Score → Graph enrichment → Brief.

This module is the single entry point used by the MCP tools and the demo
script. Keeping the full pipeline in one place means every consumer sees
the same intermediate artifacts.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date

import networkx as nx

from src.features import build_feature_vectors
from src.graph import build_graph
from src.ingestion import load_events, load_persons, load_relationships
from src.recommendation import enrich_leads_with_graph, generate_outreach_brief
from src.schemas import (
    FeatureVector,
    OutreachBrief,
    Person,
    RawEvent,
    Relationship,
    ScoredLead,
    Signal,
)
from src.scoring import explain_score, score_leads
from src.signals import build_signals


@dataclass
class PipelineState:
    """Everything the pipeline produced, kept around for inspection."""

    persons: list[Person]
    events: list[RawEvent]
    relationships: list[Relationship]
    signals: list[Signal]
    features: dict[str, FeatureVector]
    leads: list[ScoredLead]
    graph: nx.Graph

    # lookup helpers
    def person(self, person_id: str) -> Person | None:
        for p in self.persons:
            if p.person_id == person_id:
                return p
        return None

    def lead(self, person_id: str) -> ScoredLead | None:
        for l in self.leads:
            if l.person_id == person_id:
                return l
        return None


def run_pipeline(today: date | None = None) -> PipelineState:
    """Load data and run the full transformation chain."""
    today = today or date.today()

    persons = load_persons()
    events = load_events()
    relationships = load_relationships()

    signals = build_signals(events, persons, today)
    features = build_feature_vectors(signals, persons, relationships)
    leads = score_leads(features, persons, signals)

    graph = build_graph(persons, relationships)
    leads = enrich_leads_with_graph(leads, graph)

    return PipelineState(
        persons=persons,
        events=events,
        relationships=relationships,
        signals=signals,
        features=features,
        leads=leads,
        graph=graph,
    )


# ---------------------------------------------------------------------------
# Convenience functions used by the MCP tool handlers
# ---------------------------------------------------------------------------

def top_leads(state: PipelineState, k: int = 5) -> list[ScoredLead]:
    return state.leads[:k]


def explain_lead(state: PipelineState, person_id: str) -> dict:
    lead = state.lead(person_id)
    fv = state.features.get(person_id)
    if not lead or not fv:
        return {"error": f"no lead found for {person_id}"}
    return {
        "lead_score": lead.lead_score,
        "priority_rank": lead.priority_rank,
        "reasons": lead.reasons,
        "contributions": explain_score(fv),
        "feature_vector": fv.model_dump(),
    }


def brief_for_lead(state: PipelineState, person_id: str) -> OutreachBrief | None:
    lead = state.lead(person_id)
    person = state.person(person_id)
    if not lead or not person:
        return None
    return generate_outreach_brief(lead, person)
