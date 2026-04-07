"""
MCP server exposing Lead Intelligence tools to Claude.

The MCP boundary is the "contract" between deterministic backend logic
(in src/) and Claude's natural-language reasoning. Claude:

    - decides WHICH tool to call (given the advisor's question),
    - composes tool outputs into a written answer,
    - NEVER computes scores itself.

This keeps numerics auditable and lets us swap Claude for any other LLM
without touching the scoring stack.

Run:
    python -m mcp_server.server
"""

from __future__ import annotations

import json
import sys
from datetime import date
from pathlib import Path
from typing import Any

# Make the project root importable regardless of how the server is launched.
# Claude Desktop spawns this process with an arbitrary CWD, so `from src...`
# would fail without this. We prepend the repo root (parent of /mcp_server).
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from mcp.server.fastmcp import FastMCP

from src.pipeline import brief_for_lead, explain_lead, run_pipeline, top_leads
from src.schemas import EventType


# ---------------------------------------------------------------------------
# State: run the pipeline once at server start, refresh on demand.
# In production this would be a scheduled job + cache invalidation.
# ---------------------------------------------------------------------------

_state = run_pipeline(today=date(2026, 4, 5))


mcp = FastMCP("lead-intelligence")


# ---------------------------------------------------------------------------
# Tools
# ---------------------------------------------------------------------------


@mcp.tool()
def search_events(
    event_type: str | None = None,
    days: int = 30,
) -> list[dict[str, Any]]:
    """
    Return raw events in the last `days` days, optionally filtered by type.

    Use when the advisor asks:
        "What IPOs happened this month?"
        "Any recent acquisitions in biotech?"
    """
    from datetime import timedelta
    cutoff = date(2026, 4, 5) - timedelta(days=days)
    out = []
    for e in _state.events:
        if e.event_date < cutoff:
            continue
        if event_type and e.event_type.value != event_type:
            continue
        out.append(e.model_dump(mode="json"))
    return out


@mcp.tool()
def score_lead(person_id: str) -> dict[str, Any]:
    """
    Return the full ScoredLead record for a given person.

    Use when the advisor asks:
        "What's the score for Michael Torres?"
    """
    lead = _state.lead(person_id)
    if not lead:
        return {"error": f"no lead found for {person_id}"}
    return lead.model_dump(mode="json")


@mcp.tool()
def top_leads_this_week(k: int = 5) -> list[dict[str, Any]]:
    """
    Return the top-k highest-scoring leads right now.

    Use when the advisor asks:
        "Show me this week's 5 most important leads."
    """
    return [l.model_dump(mode="json") for l in top_leads(_state, k=k)]


@mcp.tool()
def explain_lead_score(person_id: str) -> dict[str, Any]:
    """
    Return the per-component contribution to a lead's score, plus the
    human-readable reasons.

    Use when the advisor asks:
        "Why is this lead ranked #1?"
    """
    return explain_lead(_state, person_id)


@mcp.tool()
def find_warm_intro(person_id: str) -> dict[str, Any]:
    """
    Return the best warm-intro path from any of our advisors to the lead.

    Use when the advisor asks:
        "Do we know anyone who can introduce us to Jennifer Walsh?"
    """
    from src.graph import find_warm_intro as _find
    intro = _find(_state.graph, person_id, max_hops=3)
    if not intro:
        return {"warm_intro_available": False}
    path, strength, advisor_id = intro
    return {
        "warm_intro_available": True,
        "path": [
            {"person_id": pid, "name": _state.graph.nodes[pid]["name"]}
            for pid in path
        ],
        "path_strength": round(strength, 4),
        "first_hop_advisor_id": advisor_id,
    }


@mcp.tool()
def generate_outreach_brief(person_id: str) -> dict[str, Any]:
    """
    Return a full advisor-ready outreach brief for the lead.

    Use when the advisor asks:
        "Draft an outreach plan for lead #1."
    """
    brief = brief_for_lead(_state, person_id)
    if not brief:
        return {"error": f"no lead found for {person_id}"}
    return brief.model_dump(mode="json")


@mcp.tool()
def compare_leads(person_ids: list[str]) -> dict[str, Any]:
    """
    Side-by-side comparison of multiple leads — scores, reasons, warm-intro
    status. Useful when the advisor asks:
        "Between Michael and Jennifer, who should I prioritize?"
    """
    rows = []
    for pid in person_ids:
        lead = _state.lead(pid)
        fv = _state.features.get(pid)
        if not lead or not fv:
            continue
        from src.scoring import explain_score
        rows.append({
            "person_id": pid,
            "name": lead.name,
            "lead_score": lead.lead_score,
            "priority_rank": lead.priority_rank,
            "primary_event": lead.primary_event.value,
            "warm_intro_available": lead.warm_intro_available,
            "contributions": explain_score(fv),
            "top_reason": lead.reasons[0] if lead.reasons else None,
        })
    return {"comparison": rows}


# ---------------------------------------------------------------------------
# Resources — read-only data Claude can fetch by URI
# ---------------------------------------------------------------------------


@mcp.resource("lead://profile/{person_id}")
def lead_profile(person_id: str) -> str:
    """Full profile for a person (JSON)."""
    person = _state.person(person_id)
    if not person:
        return json.dumps({"error": f"not found: {person_id}"})
    return json.dumps(person.model_dump(mode="json"), indent=2)


@mcp.resource("lead://timeline/{person_id}")
def lead_timeline(person_id: str) -> str:
    """All events tied to this person, most recent first."""
    events = [e for e in _state.events if e.person_id == person_id]
    events.sort(key=lambda e: e.event_date, reverse=True)
    return json.dumps(
        [e.model_dump(mode="json") for e in events], indent=2,
    )


@mcp.resource("lead://graph/{person_id}")
def lead_graph(person_id: str) -> str:
    """Immediate neighborhood of the lead in the relationship graph."""
    if person_id not in _state.graph:
        return json.dumps({"error": f"not in graph: {person_id}"})
    neighbors = []
    for neighbor in _state.graph.neighbors(person_id):
        edge = _state.graph[person_id][neighbor]
        neighbors.append({
            "person_id": neighbor,
            "name": _state.graph.nodes[neighbor].get("name"),
            "is_advisor": _state.graph.nodes[neighbor].get("is_advisor", False),
            "relationship_type": edge.get("relationship_type"),
            "strength": edge.get("strength"),
            "context": edge.get("context"),
        })
    return json.dumps({"person_id": person_id, "neighbors": neighbors}, indent=2)


if __name__ == "__main__":
    mcp.run()
