"""
Lead scoring engine — explainable, deterministic, auditable.

There is **no machine learning model here on purpose**.

Reasons:
    1. Labels are sparse: wealth-management conversions happen over quarters.
    2. Advisors need to defend every ranking to the client and the compliance
       team. A linear, weighted score with named components is far easier to
       defend than a gradient-boosted tree.
    3. Weights are hyperparameters we can tune from advisor feedback — they
       become the "knobs" the business owns.

If we later want ML, we can train it to *adjust* weights per segment, while
still emitting a weighted-sum score that stays explainable.
"""

from __future__ import annotations

from typing import Iterable

from src.schemas import (
    EventType,
    FeatureVector,
    Person,
    ScoredLead,
    Signal,
)


# ---------------------------------------------------------------------------
# Tunable weights — business-owned, not learned
# ---------------------------------------------------------------------------

SCORING_WEIGHTS: dict[str, float] = {
    "liquidity_score":    0.30,
    "recency_score":      0.25,
    "relationship_score": 0.20,
    "signal_confidence":  0.15,
    "seniority_score":    0.10,
}

assert abs(sum(SCORING_WEIGHTS.values()) - 1.0) < 1e-9, "weights must sum to 1"


# ---------------------------------------------------------------------------
# Reason generation — human-readable explanations
# ---------------------------------------------------------------------------

def _liquidity_reason(signals: list[Signal]) -> str | None:
    """Describe the largest liquidity-driving signal in plain English."""
    liquid_signals = [s for s in signals if s.estimated_liquidity > 0]
    if not liquid_signals:
        return None
    top = max(liquid_signals, key=lambda s: s.estimated_liquidity)
    dollars = f"${top.estimated_liquidity / 1_000_000:.0f}M"
    kind = {
        EventType.IPO: "Company IPO",
        EventType.ACQUISITION: "Company acquisition",
        EventType.SECONDARY_SALE: "Secondary share sale",
        EventType.REAL_ESTATE_SALE: "Real estate sale",
        EventType.COMPANY_FUNDING: "Founder secondary in funding round",
        EventType.INHERITANCE: "Inheritance event",
    }.get(top.event_type, top.event_type.value)
    return f"{kind} {top.recency_days} days ago → est. {dollars} liquidity event"


def _recency_reason(signals: list[Signal]) -> str | None:
    freshest = min(signals, key=lambda s: s.recency_days)
    if freshest.recency_days <= 14:
        return (f"Fresh signal: {freshest.event_type.value.replace('_', ' ')} "
                f"only {freshest.recency_days} days ago — inside the 2-week "
                f"engagement window")
    return None


def _relationship_reason(fv: FeatureVector, person: Person) -> str | None:
    if fv.relationship_score >= 0.8:
        return (f"Strong warm-intro path available (connection strength "
                f"{fv.relationship_score:.2f})")
    if fv.relationship_score >= 0.5:
        return f"Warm-intro path exists (strength {fv.relationship_score:.2f})"
    return None


def _seniority_reason(person: Person) -> str | None:
    if person.seniority in ("C-suite", "Partner"):
        return f"{person.seniority} at {person.company or 'leading firm'}"
    return None


def generate_reasons(
    fv: FeatureVector,
    person: Person,
    signals: list[Signal],
) -> list[str]:
    reasons: list[str] = []
    for fn in (
        lambda: _liquidity_reason(signals),
        lambda: _recency_reason(signals),
        lambda: _relationship_reason(fv, person),
        lambda: _seniority_reason(person),
    ):
        r = fn()
        if r:
            reasons.append(r)
    return reasons


# ---------------------------------------------------------------------------
# Scoring
# ---------------------------------------------------------------------------

def score_feature_vector(fv: FeatureVector) -> float:
    """Weighted sum in [0, 1]. This is the entire model."""
    return (
        SCORING_WEIGHTS["liquidity_score"]    * fv.liquidity_score
        + SCORING_WEIGHTS["recency_score"]      * fv.recency_score
        + SCORING_WEIGHTS["relationship_score"] * fv.relationship_score
        + SCORING_WEIGHTS["signal_confidence"]  * fv.signal_confidence
        + SCORING_WEIGHTS["seniority_score"]    * fv.seniority_score
    )


def score_leads(
    features: dict[str, FeatureVector],
    persons: Iterable[Person],
    signals: Iterable[Signal],
) -> list[ScoredLead]:
    """Produce the final ranked list of ScoredLeads."""
    person_by_id = {p.person_id: p for p in persons}
    sigs_by_person: dict[str, list[Signal]] = {}
    for s in signals:
        sigs_by_person.setdefault(s.person_id, []).append(s)

    scored: list[tuple[float, ScoredLead]] = []
    for person_id, fv in features.items():
        person = person_by_id[person_id]
        sigs = sigs_by_person.get(person_id, [])
        score = score_feature_vector(fv)

        # Pick the "primary event" = most liquidity-impactful signal, or
        # freshest if none carry liquidity.
        if sigs:
            primary = max(
                sigs,
                key=lambda s: (s.estimated_liquidity, -s.recency_days),
            )
        else:
            continue

        lead = ScoredLead(
            person_id=person_id,
            name=person.name,
            primary_event=primary.event_type,
            event_date=primary.event_date,
            lead_score=round(score, 4),
            priority_rank=0,  # set below
            reasons=generate_reasons(fv, person, sigs),
            warm_intro_available=fv.relationship_score >= 0.5,
        )
        scored.append((score, lead))

    scored.sort(key=lambda x: x[0], reverse=True)
    for rank, (_, lead) in enumerate(scored, start=1):
        lead.priority_rank = rank
    return [lead for _, lead in scored]


def explain_score(fv: FeatureVector) -> dict[str, float]:
    """
    Return the per-component contribution to a score so a UI can render a
    bar chart or an advisor can audit the math.
    """
    return {
        name: round(SCORING_WEIGHTS[name] * getattr(fv, name), 4)
        for name in SCORING_WEIGHTS
    }
