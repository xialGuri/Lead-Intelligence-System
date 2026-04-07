"""
Feature engineering layer: Signals + Person + Graph → FeatureVector.

All features are normalized to [0, 1] so the scoring weights in
`src/scoring.py` are directly interpretable.

We deliberately avoid learned embeddings here — every feature is a closed-form
function a human can recompute on a whiteboard during an advisor review.
"""

from __future__ import annotations

import math
from collections import defaultdict
from typing import Iterable

from src.schemas import FeatureVector, Person, Relationship, Signal


# ---------------------------------------------------------------------------
# Individual feature functions (each returns a 0..1 scalar)
# ---------------------------------------------------------------------------

def recency_score(recency_days: int, half_life_days: int = 30) -> float:
    """
    Exponential decay. A fresh event (today) scores ~1.0; one half-life ago
    scores 0.5; two half-lives ago 0.25, etc.

    Why exponential rather than linear:
        Liquidity events have a well-known "cold window" — advisors who reach
        out in the first 2 weeks win the relationship. After 90 days the
        prospect has already picked a manager.
    """
    return math.exp(-math.log(2) * recency_days / half_life_days)


def liquidity_score(estimated_liquidity_usd: float) -> float:
    """
    Log-scale because liquidity spans 5+ orders of magnitude ($100K — $1B).
    $1M → ~0.33, $10M → ~0.67, $100M → ~1.0 (capped).
    """
    if estimated_liquidity_usd <= 0:
        return 0.0
    score = math.log10(estimated_liquidity_usd) / 8.0  # 10^8 = $100M → 1.0
    return max(0.0, min(1.0, score))


def net_worth_score(estimated_net_worth: float | None) -> float:
    if not estimated_net_worth or estimated_net_worth <= 0:
        return 0.0
    score = math.log10(estimated_net_worth) / 8.0
    return max(0.0, min(1.0, score))


# Seniority is ordinal; map to a monotonic score.
SENIORITY_RANK: dict[str, float] = {
    "Retired": 0.7,      # retirees often hold the largest liquid positions
    "Partner": 0.95,
    "C-suite": 1.0,
    "SVP": 0.8,
    "VP": 0.65,
    "Director": 0.5,
    "Manager": 0.3,
}


def seniority_score(seniority: str | None) -> float:
    if not seniority:
        return 0.3
    return SENIORITY_RANK.get(seniority, 0.3)


def relationship_score(
    person_id: str,
    relationships: Iterable[Relationship],
    advisor_ids: set[str],
) -> float:
    """
    Strongest advisor-linked edge touching this person.

    A lead with a 0.9-strength connection to any advisor scores 0.9 —
    this deliberately promotes warm-intro leads in the ranking.
    """
    best = 0.0
    for r in relationships:
        if r.source_id == person_id and r.target_id in advisor_ids:
            best = max(best, r.strength)
        if r.target_id == person_id and r.source_id in advisor_ids:
            best = max(best, r.strength)
    return best


# ---------------------------------------------------------------------------
# Aggregation: per-person feature vector
# ---------------------------------------------------------------------------

def build_feature_vectors(
    signals: Iterable[Signal],
    persons: Iterable[Person],
    relationships: Iterable[Relationship],
) -> dict[str, FeatureVector]:
    """
    Aggregate signals by person and compute the feature vector.

    If a person has multiple signals we take:
        - the *maximum* recency score (freshest event wins)
        - the *maximum* liquidity score (biggest event wins)
        - the *average* source confidence
    This is intentional: advisors care about the biggest recent thing,
    not the average of everything.
    """
    person_by_id = {p.person_id: p for p in persons}
    advisor_ids = {p.person_id for p in persons if p.is_advisor}
    rel_list = list(relationships)

    # group signals per person
    by_person: dict[str, list[Signal]] = defaultdict(list)
    for s in signals:
        by_person[s.person_id].append(s)

    out: dict[str, FeatureVector] = {}
    for person_id, sigs in by_person.items():
        person = person_by_id.get(person_id)
        if not person or person.is_advisor:
            continue  # never score our own advisors as leads

        recency = max(recency_score(s.recency_days) for s in sigs)
        liquidity = max(liquidity_score(s.estimated_liquidity) for s in sigs)
        confidence = sum(s.source_confidence for s in sigs) / len(sigs)

        out[person_id] = FeatureVector(
            person_id=person_id,
            recency_score=recency,
            liquidity_score=liquidity,
            net_worth_score=net_worth_score(person.estimated_net_worth),
            relationship_score=relationship_score(person_id, rel_list, advisor_ids),
            seniority_score=seniority_score(person.seniority),
            signal_confidence=confidence,
        )
    return out
