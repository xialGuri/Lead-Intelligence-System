"""
Sanity tests for the scoring engine.

These are not exhaustive — they pin the invariants that matter most for
an explainable decision system:

    1. Weights sum to 1.0.
    2. A perfect feature vector yields a score of 1.0.
    3. A zero feature vector yields 0.0.
    4. A strong warm-intro signal beats an equal-liquidity cold lead.
"""

from __future__ import annotations

from src.schemas import FeatureVector
from src.scoring import SCORING_WEIGHTS, explain_score, score_feature_vector


def _fv(**kw) -> FeatureVector:
    defaults = dict(
        person_id="x",
        recency_score=0.0,
        liquidity_score=0.0,
        net_worth_score=0.0,
        relationship_score=0.0,
        seniority_score=0.0,
        signal_confidence=0.0,
    )
    defaults.update(kw)
    return FeatureVector(**defaults)


def test_weights_sum_to_one():
    assert abs(sum(SCORING_WEIGHTS.values()) - 1.0) < 1e-9


def test_perfect_vector_scores_one():
    fv = _fv(
        recency_score=1.0,
        liquidity_score=1.0,
        relationship_score=1.0,
        seniority_score=1.0,
        signal_confidence=1.0,
    )
    assert abs(score_feature_vector(fv) - 1.0) < 1e-9


def test_zero_vector_scores_zero():
    assert score_feature_vector(_fv()) == 0.0


def test_warm_lead_beats_cold_lead_at_same_liquidity():
    cold = _fv(liquidity_score=0.8, recency_score=0.8, signal_confidence=0.9)
    warm = _fv(liquidity_score=0.8, recency_score=0.8, signal_confidence=0.9,
               relationship_score=0.9)
    assert score_feature_vector(warm) > score_feature_vector(cold)


def test_explain_score_breakdown_sums_to_total():
    fv = _fv(
        recency_score=0.6,
        liquidity_score=0.7,
        relationship_score=0.5,
        seniority_score=0.4,
        signal_confidence=0.8,
    )
    parts = explain_score(fv)
    assert abs(sum(parts.values()) - score_feature_vector(fv)) < 1e-6
