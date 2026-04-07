"""
Recommendation layer — turns a ScoredLead into an actionable OutreachBrief.

This is where "lead intelligence" becomes "lead action". The brief is what
an advisor actually reads on Monday morning.

We keep the brief generation deterministic (templates + data), so that the
MCP layer can optionally ask Claude to *rewrite* the draft_message in a
personal voice — but the underlying facts always come from code.
"""

from __future__ import annotations

import networkx as nx

from src.schemas import (
    EventType,
    OutreachBrief,
    Person,
    ScoredLead,
)
from src.graph import find_warm_intro, recommend_advisor


# ---------------------------------------------------------------------------
# Templates — one per event type. Keep them short and factual.
# ---------------------------------------------------------------------------

HEADLINE_TEMPLATES: dict[EventType, str] = {
    EventType.IPO: "{name} — {company} IPO {days} days ago",
    EventType.ACQUISITION: "{name} — {company} acquired {days} days ago",
    EventType.SECONDARY_SALE: "{name} — recent secondary sale",
    EventType.REAL_ESTATE_SALE: "{name} — recent real estate liquidity event",
    EventType.COMPANY_FUNDING: "{name} — founder secondary in new funding round",
    EventType.EXECUTIVE_PROMOTION: "{name} — promoted to new role",
    EventType.INHERITANCE: "{name} — inheritance event",
    EventType.JOB_CHANGE: "{name} — recent role change at {company}",
}


def _days_since(lead: ScoredLead) -> int:
    from datetime import date
    return max(0, (date.today() - lead.event_date).days)


def _build_headline(lead: ScoredLead, person: Person) -> str:
    tmpl = HEADLINE_TEMPLATES.get(
        lead.primary_event,
        "{name} — high-priority lead",
    )
    return tmpl.format(
        name=person.name,
        company=person.company or "company",
        days=_days_since(lead),
    )


def _build_why_now(lead: ScoredLead) -> str:
    """One-sentence justification anchored to the top reason."""
    if lead.reasons:
        return lead.reasons[0] + (
            ". Advisors who engage inside the first 2 weeks of a liquidity event "
            "win the relationship ~3x more often."
        )
    return "High composite lead score based on recent signals."


def _build_talking_points(lead: ScoredLead, person: Person) -> list[str]:
    points: list[str] = []
    if lead.primary_event == EventType.IPO:
        points += [
            "Concentration risk from newly vested shares — diversification plan.",
            "10b5-1 plan setup before lock-up expiry.",
            "Charitable giving via donor-advised fund for tax efficiency.",
        ]
    elif lead.primary_event == EventType.ACQUISITION:
        points += [
            "Tax planning for cash + stock consideration.",
            "Earn-out structuring and escrow treatment.",
            "Family office vs. multi-family office options post-exit.",
        ]
    elif lead.primary_event == EventType.REAL_ESTATE_SALE:
        points += [
            "1031 exchange vs. reinvestment options.",
            "Liquidity deployment across fixed income / alternatives.",
        ]
    elif lead.primary_event == EventType.COMPANY_FUNDING:
        points += [
            "Secondary proceeds — diversification strategy.",
            "QSBS eligibility review.",
        ]
    else:
        points += [
            "Broader financial plan review given recent life change.",
        ]
    # Personalize with seniority / city when available
    if person.seniority in ("C-suite", "Partner"):
        points.append("Executive compensation & deferred comp review.")
    return points


def _build_draft_message(lead: ScoredLead, person: Person, channel: str) -> str:
    first_name = person.name.split()[0]
    if channel == "warm_intro":
        return (
            f"Hi [Advisor], quick ask — would you be open to making a warm intro "
            f"to {first_name}? Given the recent {lead.primary_event.value.replace('_',' ')}, "
            f"timing is excellent for a 15-minute conversation."
        )
    return (
        f"Hi {first_name}, congratulations on the recent "
        f"{lead.primary_event.value.replace('_',' ')}. I work with executives "
        f"navigating exactly this kind of event — concentration risk, tax "
        f"planning, and long-term diversification. Open to a brief call next "
        f"week?"
    )


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def enrich_leads_with_graph(
    leads: list[ScoredLead],
    graph: nx.Graph,
) -> list[ScoredLead]:
    """Populate warm-intro path + recommended advisor on each lead."""
    for lead in leads:
        intro = find_warm_intro(graph, lead.person_id, max_hops=3)
        if intro:
            path, strength, advisor_id = intro
            lead.warm_intro_path = path
            lead.warm_intro_available = True
            lead.recommended_advisor = advisor_id
            lead.outreach_strategy = (
                f"Warm intro via {graph.nodes[advisor_id]['name']} "
                f"(path strength {strength:.2f})"
            )
        else:
            lead.warm_intro_available = False
            lead.outreach_strategy = "Cold outreach — LinkedIn or email"
    return leads


def generate_outreach_brief(lead: ScoredLead, person: Person) -> OutreachBrief:
    channel = "warm_intro" if lead.warm_intro_available else "email"
    return OutreachBrief(
        lead=lead,
        headline=_build_headline(lead, person),
        why_now=_build_why_now(lead),
        talking_points=_build_talking_points(lead, person),
        suggested_channel=channel,
        draft_message=_build_draft_message(lead, person, channel),
    )
