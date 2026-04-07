"""
Synthetic dataset generator for the Lead Intelligence Copilot.

Produces three JSON files under ./data/:
    - persons.json         list[Person]
    - events.json          list[RawEvent]
    - relationships.json   list[Relationship]

The dataset is intentionally small (≈20 persons, ≈30 events) so that the
demo runs in <1 second and every lead is traceable by hand during an
interview walkthrough.
"""

from __future__ import annotations

import json
import random
from datetime import date, timedelta
from pathlib import Path

from src.schemas import EventType, Person, RawEvent, Relationship

random.seed(42)

OUT_DIR = Path(__file__).parent
TODAY = date(2026, 4, 5)


# ---------------------------------------------------------------------------
# Persons: 5 advisors + 15 prospects
# ---------------------------------------------------------------------------

ADVISORS = [
    Person(
        person_id="adv_001",
        name="Sarah Chen",
        title="Senior Wealth Advisor",
        company="Cerity Partners",
        seniority="Partner",
        city="San Francisco",
        schools=["Stanford"],
        past_companies=["Goldman Sachs", "Morgan Stanley"],
        is_advisor=True,
    ),
    Person(
        person_id="adv_002",
        name="David Kim",
        title="Wealth Advisor",
        company="Cerity Partners",
        seniority="Director",
        city="New York",
        schools=["Wharton"],
        past_companies=["JP Morgan"],
        is_advisor=True,
    ),
    Person(
        person_id="adv_003",
        name="Priya Natarajan",
        title="Senior Wealth Advisor",
        company="Cerity Partners",
        seniority="Partner",
        city="Palo Alto",
        schools=["MIT", "Harvard Business School"],
        past_companies=["Bain Capital"],
        is_advisor=True,
    ),
]

PROSPECTS = [
    Person(
        person_id="p_001",
        name="Michael Torres",
        title="CTO",
        company="Nimbus Robotics",
        seniority="C-suite",
        city="San Francisco",
        estimated_net_worth=8_000_000,
        schools=["Stanford"],
        past_companies=["Google", "Tesla"],
    ),
    Person(
        person_id="p_002",
        name="Jennifer Walsh",
        title="Founder & CEO",
        company="Lattice Bio",
        seniority="C-suite",
        city="Boston",
        estimated_net_worth=25_000_000,
        schools=["MIT"],
        past_companies=["Genentech"],
    ),
    Person(
        person_id="p_003",
        name="Arjun Mehta",
        title="VP Engineering",
        company="Helios Cloud",
        seniority="VP",
        city="San Francisco",
        estimated_net_worth=3_500_000,
        schools=["Stanford"],
        past_companies=["Amazon"],
    ),
    Person(
        person_id="p_004",
        name="Elena Rodriguez",
        title="Managing Director",
        company="Evergreen Capital",
        seniority="Partner",
        city="New York",
        estimated_net_worth=15_000_000,
        schools=["Wharton"],
        past_companies=["JP Morgan", "Blackstone"],
    ),
    Person(
        person_id="p_005",
        name="Thomas Blackwood",
        title="Retired",
        company=None,
        seniority="Retired",
        city="Greenwich",
        estimated_net_worth=40_000_000,
        schools=["Harvard Business School"],
        past_companies=["Bain Capital"],
    ),
    Person(
        person_id="p_006",
        name="Lauren Hayashi",
        title="Chief Product Officer",
        company="Nimbus Robotics",
        seniority="C-suite",
        city="San Francisco",
        estimated_net_worth=6_000_000,
        schools=["Berkeley"],
        past_companies=["Meta"],
    ),
    Person(
        person_id="p_007",
        name="Robert Chen",
        title="SVP Sales",
        company="Helios Cloud",
        seniority="SVP",
        city="Austin",
        estimated_net_worth=2_800_000,
        schools=["UT Austin"],
        past_companies=["Oracle"],
    ),
    Person(
        person_id="p_008",
        name="Natasha Volkov",
        title="Founder",
        company="Orchid AI",
        seniority="C-suite",
        city="Palo Alto",
        estimated_net_worth=12_000_000,
        schools=["MIT"],
        past_companies=["OpenAI"],
    ),
]

PERSONS = ADVISORS + PROSPECTS


# ---------------------------------------------------------------------------
# Events: mix of high-signal (IPO, sale) and low-signal (job change)
# ---------------------------------------------------------------------------

def _d(days_ago: int) -> date:
    return TODAY - timedelta(days=days_ago)


EVENTS = [
    RawEvent(
        event_id="e_001",
        person_id="p_001",
        event_type=EventType.IPO,
        event_date=_d(12),
        source="sec_filing",
        raw_payload={"ticker": "NMBS", "offering_size_usd": 850_000_000},
        notional_value=45_000_000,  # est. personal liquidity at IPO
    ),
    RawEvent(
        event_id="e_002",
        person_id="p_006",
        event_type=EventType.IPO,
        event_date=_d(12),
        source="sec_filing",
        raw_payload={"ticker": "NMBS", "offering_size_usd": 850_000_000},
        notional_value=18_000_000,
    ),
    RawEvent(
        event_id="e_003",
        person_id="p_002",
        event_type=EventType.ACQUISITION,
        event_date=_d(4),
        source="press_release",
        raw_payload={"acquirer": "Pfizer", "deal_size_usd": 2_100_000_000},
        notional_value=180_000_000,
    ),
    RawEvent(
        event_id="e_004",
        person_id="p_003",
        event_type=EventType.JOB_CHANGE,
        event_date=_d(2),
        source="linkedin",
        raw_payload={"from": "Helios Cloud", "to": "Nimbus Robotics"},
        notional_value=None,
    ),
    RawEvent(
        event_id="e_005",
        person_id="p_004",
        event_type=EventType.EXECUTIVE_PROMOTION,
        event_date=_d(20),
        source="press_release",
        raw_payload={"new_title": "Managing Partner"},
        notional_value=None,
    ),
    RawEvent(
        event_id="e_006",
        person_id="p_005",
        event_type=EventType.REAL_ESTATE_SALE,
        event_date=_d(30),
        source="public_records",
        raw_payload={"property": "Greenwich estate", "sale_price_usd": 22_000_000},
        notional_value=22_000_000,
    ),
    RawEvent(
        event_id="e_007",
        person_id="p_008",
        event_type=EventType.COMPANY_FUNDING,
        event_date=_d(6),
        source="press_release",
        raw_payload={"round": "Series C", "amount_usd": 150_000_000,
                     "founder_secondary_usd": 15_000_000},
        notional_value=15_000_000,
    ),
    RawEvent(
        event_id="e_008",
        person_id="p_007",
        event_type=EventType.SECONDARY_SALE,
        event_date=_d(90),
        source="crm",
        raw_payload={"note": "Sold $2M of Helios shares"},
        notional_value=2_000_000,
    ),
    RawEvent(
        event_id="e_009",
        person_id="p_001",
        event_type=EventType.REFERRAL,
        event_date=_d(1),
        source="crm",
        raw_payload={"referred_by": "adv_001"},
        notional_value=None,
    ),
]


# ---------------------------------------------------------------------------
# Relationships: build a small but meaningful graph
# ---------------------------------------------------------------------------

RELATIONSHIPS = [
    # adv_001 (Sarah) ↔ p_001 (Michael): same school (Stanford) + past firm Goldman
    Relationship(source_id="adv_001", target_id="p_001",
                 relationship_type="same_school", strength=0.7,
                 context="Stanford alumni network"),
    # adv_003 (Priya) ↔ p_005 (Thomas): past company Bain Capital
    Relationship(source_id="adv_003", target_id="p_005",
                 relationship_type="same_company", strength=0.85,
                 context="Bain Capital, overlap 2010-2013"),
    # adv_003 (Priya) ↔ p_002 (Jennifer): MIT
    Relationship(source_id="adv_003", target_id="p_002",
                 relationship_type="same_school", strength=0.65,
                 context="MIT alumni"),
    # adv_002 (David) ↔ p_004 (Elena): Wharton + JP Morgan
    Relationship(source_id="adv_002", target_id="p_004",
                 relationship_type="same_company", strength=0.9,
                 context="JP Morgan, direct colleagues 2015-2018"),
    # p_001 ↔ p_006: same current company
    Relationship(source_id="p_001", target_id="p_006",
                 relationship_type="same_company", strength=0.95,
                 context="Nimbus Robotics exec team"),
    # p_001 referral from adv_001
    Relationship(source_id="adv_001", target_id="p_001",
                 relationship_type="referral", strength=1.0,
                 context="Warm referral via mutual contact"),
    # adv_003 ↔ p_008: MIT
    Relationship(source_id="adv_003", target_id="p_008",
                 relationship_type="same_school", strength=0.6,
                 context="MIT alumni"),
]


# ---------------------------------------------------------------------------
# Write out
# ---------------------------------------------------------------------------

def main() -> None:
    (OUT_DIR / "persons.json").write_text(
        json.dumps([p.model_dump() for p in PERSONS], default=str, indent=2)
    )
    (OUT_DIR / "events.json").write_text(
        json.dumps([e.model_dump() for e in EVENTS], default=str, indent=2)
    )
    (OUT_DIR / "relationships.json").write_text(
        json.dumps([r.model_dump() for r in RELATIONSHIPS], default=str, indent=2)
    )
    print(f"Wrote {len(PERSONS)} persons, {len(EVENTS)} events, "
          f"{len(RELATIONSHIPS)} relationships to {OUT_DIR}")


if __name__ == "__main__":
    main()
