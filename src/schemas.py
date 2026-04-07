"""
Pydantic schemas for the Lead Intelligence pipeline.

Design note:
    Each layer of the pipeline (Event → Signal → Feature → Lead) has its own
    schema. This keeps transformations explicit and makes it easy to validate
    the output of every stage. It also forces us to name every field that
    flows into the scoring model, which is essential for explainability.
"""

from __future__ import annotations

from datetime import date, datetime
from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


# ---------------------------------------------------------------------------
# 1. Raw entities
# ---------------------------------------------------------------------------


class EventType(str, Enum):
    """Canonical event taxonomy — the finite set of things we care about."""

    IPO = "ipo"
    ACQUISITION = "acquisition"
    SECONDARY_SALE = "secondary_sale"
    INHERITANCE = "inheritance"
    EXECUTIVE_PROMOTION = "executive_promotion"
    JOB_CHANGE = "job_change"
    COMPANY_FUNDING = "company_funding"
    REAL_ESTATE_SALE = "real_estate_sale"
    REFERRAL = "referral"


class Person(BaseModel):
    """A potential lead or an advisor (both are people in the graph)."""

    person_id: str
    name: str
    title: Optional[str] = None
    company: Optional[str] = None
    seniority: Optional[str] = None  # e.g. "C-suite", "VP", "Director"
    city: Optional[str] = None
    estimated_net_worth: Optional[float] = None  # USD
    schools: list[str] = Field(default_factory=list)
    past_companies: list[str] = Field(default_factory=list)
    is_advisor: bool = False


class RawEvent(BaseModel):
    """Event as emitted by an ingestion source — unnormalized."""

    event_id: str
    person_id: str
    event_type: EventType
    event_date: date
    source: str           # "sec_filing", "press_release", "linkedin", "crm"
    raw_payload: dict     # freeform source-specific fields
    notional_value: Optional[float] = None  # USD, if available from source


class Relationship(BaseModel):
    """An edge in the relationship graph."""

    source_id: str
    target_id: str
    relationship_type: str   # "same_company", "same_school", "linkedin", "referral"
    strength: float = 0.5    # 0..1
    context: Optional[str] = None  # e.g. "Goldman Sachs 2018-2021"


# ---------------------------------------------------------------------------
# 2. Signal layer
# ---------------------------------------------------------------------------


class Signal(BaseModel):
    """
    A normalized, decision-ready version of a RawEvent.

    Why we need this layer:
        Raw events are messy (different sources, different fields, missing
        values). A Signal is the contract that the scoring engine consumes.
    """

    signal_id: str
    person_id: str
    event_type: EventType
    event_date: date
    recency_days: int               # days since event
    estimated_liquidity: float      # USD, imputed if source lacks it
    geographic_relevance: float     # 0..1, vs. advisor coverage footprint
    source_confidence: float        # 0..1, trust in the source


# ---------------------------------------------------------------------------
# 3. Feature layer
# ---------------------------------------------------------------------------


class FeatureVector(BaseModel):
    """
    Per-person feature vector fed into the scoring engine.

    All features are normalized to 0..1 so weights are directly interpretable.
    """

    person_id: str
    recency_score: float         # fresh events score higher
    liquidity_score: float       # from estimated liquidity event size
    net_worth_score: float       # from pre-existing wealth estimate
    relationship_score: float    # warm-intro availability
    seniority_score: float       # title / role seniority
    signal_confidence: float     # aggregate source trust
    advisor_flag: bool = False   # already owned by an advisor
    engagement_score: float = 0.0  # prior meetings, email opens, etc.


# ---------------------------------------------------------------------------
# 4. Lead layer (scoring output)
# ---------------------------------------------------------------------------


class ScoredLead(BaseModel):
    """Final output of the scoring engine — what the advisor sees."""

    person_id: str
    name: str
    primary_event: EventType
    event_date: date
    lead_score: float                # 0..1
    priority_rank: int               # 1 = highest priority
    reasons: list[str]               # human-readable explanations
    warm_intro_available: bool
    warm_intro_path: Optional[list[str]] = None  # person_ids along the path
    recommended_advisor: Optional[str] = None
    outreach_strategy: Optional[str] = None
    computed_at: datetime = Field(default_factory=datetime.utcnow)


class OutreachBrief(BaseModel):
    """A fully-composed brief an advisor can act on without further work."""

    lead: ScoredLead
    headline: str                    # one-line hook
    why_now: str                     # explanation of timing
    talking_points: list[str]
    suggested_channel: str           # "warm_intro", "email", "linkedin_dm"
    draft_message: str
