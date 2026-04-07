"""
Signal processing layer: RawEvent → Signal.

Design note:
    We do three things here that the raw feed cannot do for us:

    1. **Liquidity imputation.** If the source didn't give us a dollar value,
       we impute one from event type + person net worth. A CTO of a newly
       IPO'd unicorn is assumed to have unlocked *something*, even if the
       S-1 didn't spell it out.
    2. **Geographic relevance.** Weighted by advisor coverage footprint.
    3. **Source confidence.** SEC filings > press releases > LinkedIn > CRM
       gossip. This feeds directly into the scoring model.
"""

from __future__ import annotations

from datetime import date
from typing import Iterable

from src.schemas import EventType, Person, RawEvent, Signal


# ---------------------------------------------------------------------------
# Static lookups
# ---------------------------------------------------------------------------

# Trust we place in a source, by name. Calibrated by looking at historical
# precision of each source when compared to known liquidity events.
SOURCE_CONFIDENCE: dict[str, float] = {
    "sec_filing": 0.98,
    "public_records": 0.95,
    "press_release": 0.85,
    "crm": 0.80,
    "linkedin": 0.65,
}

# Fraction of notional value that typically becomes personal liquidity
# for the subject of the event. These are rough advisor heuristics, not
# trained parameters — the point is they're auditable.
LIQUIDITY_MULTIPLIER: dict[EventType, float] = {
    EventType.IPO: 1.0,                   # notional already personal
    EventType.ACQUISITION: 1.0,
    EventType.SECONDARY_SALE: 1.0,
    EventType.INHERITANCE: 1.0,
    EventType.REAL_ESTATE_SALE: 0.6,      # net after mortgage/taxes
    EventType.COMPANY_FUNDING: 1.0,
    EventType.EXECUTIVE_PROMOTION: 0.0,   # promotion ≠ cash event
    EventType.JOB_CHANGE: 0.0,
    EventType.REFERRAL: 0.0,
}

# Cities we actively cover — events elsewhere are still relevant but downweighted.
ADVISOR_COVERAGE: set[str] = {
    "San Francisco", "Palo Alto", "New York", "Boston",
    "Greenwich", "Austin", "Los Angeles", "Chicago",
}


# ---------------------------------------------------------------------------
# Core transformation
# ---------------------------------------------------------------------------

def _recency_days(event_date: date, today: date) -> int:
    return max(0, (today - event_date).days)


def _impute_liquidity(event: RawEvent, person: Person | None) -> float:
    """Estimate the personal liquidity implied by an event."""
    mult = LIQUIDITY_MULTIPLIER.get(event.event_type, 0.0)

    # Case 1: source already gave us a dollar value
    if event.notional_value is not None:
        return event.notional_value * mult

    # Case 2: infer from person's prior wealth
    if person and person.estimated_net_worth:
        # Promotions / job changes don't create liquidity but we still flag
        # the person — return 0 and let the recency/seniority signals drive.
        return person.estimated_net_worth * 0.05 * mult

    return 0.0


def _geographic_relevance(person: Person | None) -> float:
    if not person or not person.city:
        return 0.5
    return 1.0 if person.city in ADVISOR_COVERAGE else 0.5


def event_to_signal(
    event: RawEvent,
    person: Person | None,
    today: date,
) -> Signal:
    """Convert one raw event into a normalized signal."""
    return Signal(
        signal_id=f"sig_{event.event_id}",
        person_id=event.person_id,
        event_type=event.event_type,
        event_date=event.event_date,
        recency_days=_recency_days(event.event_date, today),
        estimated_liquidity=_impute_liquidity(event, person),
        geographic_relevance=_geographic_relevance(person),
        source_confidence=SOURCE_CONFIDENCE.get(event.source, 0.5),
    )


def build_signals(
    events: Iterable[RawEvent],
    persons: Iterable[Person],
    today: date,
) -> list[Signal]:
    """Batch transform a list of events into signals."""
    person_by_id = {p.person_id: p for p in persons}
    return [event_to_signal(e, person_by_id.get(e.person_id), today) for e in events]
