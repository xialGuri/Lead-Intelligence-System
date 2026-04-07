"""
Interview walkthrough script.

Run this end-to-end to demonstrate the Lead Intelligence Copilot on the
synthetic dataset. It prints every intermediate artifact so an interviewer
can follow the transformation:

    Raw Event → Signal → Feature → Score → Brief

Usage:
    python -m data.generate_mock_data   # one-time, builds the JSON files
    python -m demo.demo_scenario
"""

from __future__ import annotations

import json
from datetime import date

from src.pipeline import brief_for_lead, explain_lead, run_pipeline, top_leads
from src.scoring import SCORING_WEIGHTS


SEPARATOR = "=" * 72


def _section(title: str) -> None:
    print(f"\n{SEPARATOR}\n{title}\n{SEPARATOR}")


def _dump(obj) -> None:
    print(json.dumps(obj, default=str, indent=2))


def main() -> None:
    _section("STEP 0 — Pipeline run (2026-04-05)")
    state = run_pipeline(today=date(2026, 4, 5))
    print(f"Loaded: {len(state.persons)} persons, "
          f"{len(state.events)} events, "
          f"{len(state.relationships)} relationships")
    print(f"Produced: {len(state.signals)} signals, "
          f"{len(state.features)} feature vectors, "
          f"{len(state.leads)} scored leads")

    _section("STEP 1 — Scoring weights (business-owned, explainable)")
    _dump(SCORING_WEIGHTS)

    _section("STEP 2 — Top 5 leads this week")
    for lead in top_leads(state, k=5):
        print(f"#{lead.priority_rank}  score={lead.lead_score:.3f}  "
              f"{lead.name}  ({lead.primary_event.value})")
        for r in lead.reasons:
            print(f"        · {r}")
        if lead.warm_intro_available:
            print(f"        ✓ warm intro via advisor {lead.recommended_advisor}")

    # Walk through the #1 lead in full detail
    if not state.leads:
        return
    top = state.leads[0]

    _section(f"STEP 3 — Why is {top.name} ranked #1?")
    _dump(explain_lead(state, top.person_id))

    _section(f"STEP 4 — Warm intro path to {top.name}")
    from src.graph import find_warm_intro
    intro = find_warm_intro(state.graph, top.person_id, max_hops=3)
    if intro:
        path, strength, advisor_id = intro
        print(f"Path strength: {strength:.3f}")
        print("Path:")
        for pid in path:
            node = state.graph.nodes[pid]
            marker = "★" if node.get("is_advisor") else " "
            print(f"  {marker} {pid}  {node.get('name')}")
    else:
        print("No warm intro path found within 3 hops.")

    _section(f"STEP 5 — Outreach brief for {top.name}")
    brief = brief_for_lead(state, top.person_id)
    if brief:
        print(f"Headline       : {brief.headline}")
        print(f"Why now        : {brief.why_now}")
        print(f"Channel        : {brief.suggested_channel}")
        print(f"Talking points :")
        for tp in brief.talking_points:
            print(f"   - {tp}")
        print(f"\nDraft message  :\n{brief.draft_message}")

    _section("STEP 6 — Interview talking points")
    print("""
1.  WHY NO BLACK-BOX MODEL?
    Wealth management conversions are slow and sparse. Advisors need to
    justify every ranking to clients and compliance. A weighted, explainable
    score beats a 0.9-AUC classifier nobody trusts.

2.  WHY A SIGNAL LAYER?
    Raw events differ by source (SEC vs. LinkedIn vs. CRM). Normalizing them
    into Signals (recency, imputed liquidity, geographic relevance, source
    confidence) gives the scoring engine a single clean contract to consume.

3.  WHY PROMOTE WARM LEADS?
    Conversion economics: a warm intro converts ~3x more often than a cold
    one. Relationship score is directly in the weighted sum so warm leads
    rise in the ranking automatically.

4.  WHERE DOES CLAUDE FIT?
    Claude is an orchestrator, not a calculator. Through MCP tools it picks
    the right function to call, composes the answer, and drafts messages.
    All numerics come from deterministic Python — fully auditable.

5.  HOW WOULD YOU EVOLVE THIS?
    - Learn segment-specific weights from advisor feedback (bandit / logistic
      regression on outreach outcomes).
    - Add more signal sources (Form 4 insider sales, probate filings).
    - Replace networkx with a real graph DB once the graph grows past
      100K nodes.
    - Add a feedback loop where advisor 'dismissed' signals become negative
      labels.
""")


if __name__ == "__main__":
    main()
