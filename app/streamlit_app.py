"""
Lead Intelligence Copilot — Streamlit dashboard.

Run:
    streamlit run app/streamlit_app.py

The dashboard is a thin visualization layer on top of `src.pipeline`. It
never computes scores on its own — every number rendered here comes from
the same deterministic pipeline the MCP tools use. This keeps the demo
truthful: what the advisor sees in Streamlit is exactly what Claude would
see through MCP.
"""

from __future__ import annotations

import sys
from pathlib import Path

# Make the project root importable regardless of how Streamlit is launched.
# Streamlit sets CWD to the script's directory, so `from src...` would fail
# without this. We prepend the repo root (parent of /app) to sys.path.
_PROJECT_ROOT = Path(__file__).resolve().parent.parent
if str(_PROJECT_ROOT) not in sys.path:
    sys.path.insert(0, str(_PROJECT_ROOT))

from datetime import date

import networkx as nx
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from src.pipeline import (
    PipelineState,
    brief_for_lead,
    explain_lead,
    run_pipeline,
)
from src.scoring import SCORING_WEIGHTS


# ---------------------------------------------------------------------------
# Page config + cached pipeline run
# ---------------------------------------------------------------------------

st.set_page_config(
    page_title="Lead Intelligence Copilot",
    page_icon="*",
    layout="wide",
)


@st.cache_data(show_spinner="Running Lead Intelligence pipeline...")
def _load_state(as_of: str) -> PipelineState:
    """Cached pipeline run. Key off `as_of` so we can re-run by changing date."""
    return run_pipeline(today=date.fromisoformat(as_of))


# ---------------------------------------------------------------------------
# Sidebar controls
# ---------------------------------------------------------------------------

st.sidebar.title("Lead Intelligence")
st.sidebar.caption("Event-driven, explainable lead scoring for wealth advisors")

as_of = st.sidebar.date_input("As-of date", value=date(2026, 4, 5))
top_k = st.sidebar.slider("Top-K leads to display", 3, 10, 5)

state = _load_state(as_of.isoformat())

st.sidebar.markdown("---")
st.sidebar.subheader("Pipeline stats")
st.sidebar.metric("Persons loaded", len(state.persons))
st.sidebar.metric("Raw events", len(state.events))
st.sidebar.metric("Signals built", len(state.signals))
st.sidebar.metric("Scored leads", len(state.leads))

st.sidebar.markdown("---")
st.sidebar.subheader("Scoring weights")
weights_df = pd.DataFrame(
    [{"component": k, "weight": v} for k, v in SCORING_WEIGHTS.items()]
)
st.sidebar.dataframe(weights_df, hide_index=True, use_container_width=True)


# ---------------------------------------------------------------------------
# Header
# ---------------------------------------------------------------------------

st.title("Lead Intelligence Copilot")
st.caption(
    "Raw Event → Signal → Feature → Lead Score → Outreach.  "
    "Every number on this page is produced by deterministic, auditable code."
)


# ---------------------------------------------------------------------------
# Section 1 — Top leads table
# ---------------------------------------------------------------------------

st.subheader(f"Top {top_k} leads this week")

leads_df = pd.DataFrame([
    {
        "rank": l.priority_rank,
        "name": l.name,
        "event": l.primary_event.value,
        "event_date": l.event_date,
        "score": l.lead_score,
        "warm_intro": "YES" if l.warm_intro_available else "no",
        "advisor": l.recommended_advisor or "-",
        "top_reason": l.reasons[0] if l.reasons else "",
    }
    for l in state.leads[:top_k]
])

st.dataframe(
    leads_df,
    hide_index=True,
    use_container_width=True,
    column_config={
        "score": st.column_config.ProgressColumn(
            "lead_score", min_value=0.0, max_value=1.0, format="%.3f"
        ),
    },
)


# ---------------------------------------------------------------------------
# Section 2 — Drill into a single lead
# ---------------------------------------------------------------------------

st.markdown("---")
st.subheader("Lead drill-down")

lead_options = {
    f"#{l.priority_rank}  {l.name}  —  score {l.lead_score:.3f}": l.person_id
    for l in state.leads[:top_k]
}
selected_label = st.selectbox("Select a lead", list(lead_options.keys()))
selected_id = lead_options[selected_label]

lead = state.lead(selected_id)
person = state.person(selected_id)
fv = state.features.get(selected_id)
explanation = explain_lead(state, selected_id)

col_a, col_b = st.columns([1, 1])

# ---- Score breakdown (bar chart of per-component contributions) ----
with col_a:
    st.markdown("#### Score breakdown (why this score)")
    contrib = explanation["contributions"]
    contrib_df = pd.DataFrame(
        [{"component": k, "contribution": v} for k, v in contrib.items()]
    ).sort_values("contribution", ascending=True)
    fig = px.bar(
        contrib_df,
        x="contribution",
        y="component",
        orientation="h",
        text="contribution",
        range_x=[0, 0.35],
    )
    fig.update_traces(texttemplate="%{text:.3f}", textposition="outside")
    fig.update_layout(height=300, margin=dict(l=10, r=10, t=10, b=10))
    st.plotly_chart(fig, use_container_width=True)

    st.metric("Total lead score", f"{lead.lead_score:.3f}",
              f"priority rank #{lead.priority_rank}")

# ---- Raw feature vector (radar chart) ----
with col_b:
    st.markdown("#### Feature vector (normalized 0-1)")
    radar_fields = [
        "recency_score", "liquidity_score", "relationship_score",
        "seniority_score", "signal_confidence", "net_worth_score",
    ]
    values = [getattr(fv, f) for f in radar_fields]
    fig = go.Figure(data=go.Scatterpolar(
        r=values + [values[0]],
        theta=radar_fields + [radar_fields[0]],
        fill="toself",
        name=lead.name,
    ))
    fig.update_layout(
        polar=dict(radialaxis=dict(visible=True, range=[0, 1])),
        showlegend=False,
        height=340,
        margin=dict(l=20, r=20, t=20, b=20),
    )
    st.plotly_chart(fig, use_container_width=True)


# ---- Reasons + person profile ----
col_c, col_d = st.columns([1, 1])

with col_c:
    st.markdown("#### Why now")
    for r in lead.reasons:
        st.markdown(f"- {r}")

with col_d:
    st.markdown("#### Profile")
    st.write({
        "name": person.name,
        "title": person.title,
        "company": person.company,
        "seniority": person.seniority,
        "city": person.city,
        "estimated_net_worth": person.estimated_net_worth,
        "schools": person.schools,
        "past_companies": person.past_companies,
    })


# ---------------------------------------------------------------------------
# Section 3 — Relationship graph visualization
# ---------------------------------------------------------------------------

st.markdown("---")
st.subheader("Relationship graph — warm intro discovery")


def _graph_figure(g: nx.Graph, highlight_path: list[str] | None) -> go.Figure:
    """Render the whole graph with an optional highlighted path."""
    pos = nx.spring_layout(g, seed=42, k=0.9)

    edge_x, edge_y = [], []
    hi_edge_x, hi_edge_y = [], []
    highlight_edges: set[tuple[str, str]] = set()
    if highlight_path:
        for u, v in zip(highlight_path[:-1], highlight_path[1:]):
            highlight_edges.add(frozenset((u, v)))

    for u, v in g.edges():
        x0, y0 = pos[u]
        x1, y1 = pos[v]
        if frozenset((u, v)) in highlight_edges:
            hi_edge_x += [x0, x1, None]
            hi_edge_y += [y0, y1, None]
        else:
            edge_x += [x0, x1, None]
            edge_y += [y0, y1, None]

    edge_trace = go.Scatter(
        x=edge_x, y=edge_y, mode="lines",
        line=dict(width=1, color="#cccccc"), hoverinfo="none",
    )
    hi_edge_trace = go.Scatter(
        x=hi_edge_x, y=hi_edge_y, mode="lines",
        line=dict(width=4, color="#ff6b6b"), hoverinfo="none",
    )

    node_x, node_y, node_text, node_color, node_size = [], [], [], [], []
    for n, d in g.nodes(data=True):
        x, y = pos[n]
        node_x.append(x)
        node_y.append(y)
        node_text.append(
            f"{d.get('name')}<br>{'advisor' if d.get('is_advisor') else 'prospect'}"
        )
        if d.get("is_advisor"):
            node_color.append("#2e86de")
        elif highlight_path and n == highlight_path[-1]:
            node_color.append("#ff6b6b")
        elif highlight_path and n in highlight_path:
            node_color.append("#feca57")
        else:
            node_color.append("#a0a0a0")
        node_size.append(22 if d.get("is_advisor") else 16)

    node_trace = go.Scatter(
        x=node_x, y=node_y, mode="markers+text",
        text=[g.nodes[n].get("name", n) for n in g.nodes()],
        textposition="top center",
        hovertext=node_text, hoverinfo="text",
        marker=dict(size=node_size, color=node_color, line=dict(width=1, color="#333")),
    )

    fig = go.Figure(data=[edge_trace, hi_edge_trace, node_trace])
    fig.update_layout(
        showlegend=False,
        height=520,
        margin=dict(l=10, r=10, t=10, b=10),
        xaxis=dict(visible=False),
        yaxis=dict(visible=False),
    )
    return fig


st.plotly_chart(
    _graph_figure(state.graph, lead.warm_intro_path),
    use_container_width=True,
)
st.caption(
    "Blue = advisor, red = selected lead, yellow = intermediate hops on the "
    "highlighted warm-intro path."
)


# ---------------------------------------------------------------------------
# Section 4 — Outreach brief
# ---------------------------------------------------------------------------

st.markdown("---")
st.subheader("Outreach brief")

brief = brief_for_lead(state, selected_id)
if brief:
    st.markdown(f"**Headline:** {brief.headline}")
    st.markdown(f"**Why now:** {brief.why_now}")
    st.markdown(f"**Channel:** `{brief.suggested_channel}`")

    st.markdown("**Talking points:**")
    for tp in brief.talking_points:
        st.markdown(f"- {tp}")

    st.markdown("**Draft message:**")
    st.code(brief.draft_message, language="text")

    if lead.warm_intro_available and lead.warm_intro_path:
        path_names = " → ".join(
            state.graph.nodes[p].get("name", p) for p in lead.warm_intro_path
        )
        st.success(f"Warm intro path: {path_names}")
    else:
        st.info("No warm-intro path found within 3 hops — cold outreach recommended.")


# ---------------------------------------------------------------------------
# Section 5 — Full pipeline inspection (expand/collapse)
# ---------------------------------------------------------------------------

st.markdown("---")
with st.expander("Inspect pipeline artifacts (Event → Signal → Feature)"):
    tab1, tab2, tab3 = st.tabs(["Raw Events", "Signals", "Features"])

    with tab1:
        events_df = pd.DataFrame([
            {
                "event_id": e.event_id,
                "person_id": e.person_id,
                "event_type": e.event_type.value,
                "event_date": e.event_date,
                "source": e.source,
                "notional_value": e.notional_value,
            }
            for e in state.events
        ])
        st.dataframe(events_df, hide_index=True, use_container_width=True)

    with tab2:
        signals_df = pd.DataFrame([
            {
                "signal_id": s.signal_id,
                "person_id": s.person_id,
                "event_type": s.event_type.value,
                "recency_days": s.recency_days,
                "estimated_liquidity": s.estimated_liquidity,
                "geographic_relevance": s.geographic_relevance,
                "source_confidence": s.source_confidence,
            }
            for s in state.signals
        ])
        st.dataframe(signals_df, hide_index=True, use_container_width=True)

    with tab3:
        features_df = pd.DataFrame([fv.model_dump() for fv in state.features.values()])
        st.dataframe(features_df, hide_index=True, use_container_width=True)
