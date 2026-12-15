"""Theme system, shared UI components, and Plotly styling for EventPilot."""

from __future__ import annotations

from html import escape
from typing import Any

import plotly.graph_objects as go
import streamlit as st

THEME_PALETTES: dict[str, dict[str, Any]] = {
    "Light": {
        "bg": "#F8FAFC",
        "surface": "#FFFFFF",
        "surface_alt": "#F1F5F9",
        "sidebar_bg": "#FFFFFF",
        "sidebar_border": "#E2E8F0",
        "border": "#E2E8F0",
        "text": "#0F172A",
        "muted": "#64748B",
        "accent": "#2563EB",
        "accent_hover": "#1D4ED8",
        "accent_soft": "#EFF6FF",
        "accent_text": "#1E40AF",
        "success_bg": "#ECFDF5",
        "success_text": "#047857",
        "warn_bg": "#FFFBEB",
        "warn_text": "#B45309",
        "danger_bg": "#FEF2F2",
        "danger_text": "#B91C1C",
        "grid": "#E2E8F0",
        "chart_colors": [
            "#2563EB",
            "#0EA5E9",
            "#10B981",
            "#6366F1",
            "#F59E0B",
            "#EC4899",
            "#64748B",
            "#14B8A6",
        ],
    },
    "Dark": {
        "bg": "#0B1120",
        "surface": "#111827",
        "surface_alt": "#1E293B",
        "sidebar_bg": "#0F172A",
        "sidebar_border": "#1E293B",
        "border": "#263244",
        "text": "#F1F5F9",
        "muted": "#94A3B8",
        "accent": "#3B82F6",
        "accent_hover": "#2563EB",
        "accent_soft": "#172554",
        "accent_text": "#93C5FD",
        "success_bg": "#052E16",
        "success_text": "#6EE7B7",
        "warn_bg": "#451A03",
        "warn_text": "#FCD34D",
        "danger_bg": "#450A0A",
        "danger_text": "#FCA5A5",
        "grid": "#263244",
        "chart_colors": [
            "#60A5FA",
            "#38BDF8",
            "#34D399",
            "#818CF8",
            "#FBBF24",
            "#F472B6",
            "#94A3B8",
            "#2DD4BF",
        ],
    },
    "Neutral Professional": {
        "bg": "#F5F4F0",
        "surface": "#FFFFFF",
        "surface_alt": "#EFECE6",
        "sidebar_bg": "#FAF9F6",
        "sidebar_border": "#DDD9D0",
        "border": "#DFDBD2",
        "text": "#1C1917",
        "muted": "#57534E",
        "accent": "#0F766E",
        "accent_hover": "#115E59",
        "accent_soft": "#F0FDFA",
        "accent_text": "#115E59",
        "success_bg": "#ECFDF5",
        "success_text": "#065F46",
        "warn_bg": "#FEF3C7",
        "warn_text": "#92400E",
        "danger_bg": "#FEF2F2",
        "danger_text": "#991B1B",
        "grid": "#E5E2DA",
        "chart_colors": [
            "#0F766E",
            "#334155",
            "#0284C7",
            "#D97706",
            "#4F46E5",
            "#059669",
            "#78716C",
            "#BE185D",
        ],
    },
}


def get_palette(theme_name: str) -> dict[str, Any]:
    return THEME_PALETTES.get(theme_name, THEME_PALETTES["Light"])


def navigate_to(page: str, event_id: int | None = None) -> None:
    """Switch active page cleanly via session state."""
    st.session_state["current_page"] = page
    if event_id is not None:
        st.session_state["active_event_id"] = int(event_id)
    st.rerun()


def apply_theme(theme_name: str) -> None:
    """Inject clean, consistent CSS variables and component styles for the selected theme."""
    p = get_palette(theme_name)
    css = f"""
    <style>
        @import url('https://fonts.googleapis.com/css2?family=Inter:wght@400;500;600;700&display=swap');

        :root {{
            --ep-bg: {p['bg']};
            --ep-surface: {p['surface']};
            --ep-surface-alt: {p['surface_alt']};
            --ep-sidebar-bg: {p['sidebar_bg']};
            --ep-sidebar-border: {p['sidebar_border']};
            --ep-border: {p['border']};
            --ep-text: {p['text']};
            --ep-muted: {p['muted']};
            --ep-accent: {p['accent']};
            --ep-accent-hover: {p['accent_hover']};
            --ep-accent-soft: {p['accent_soft']};
            --ep-accent-text: {p['accent_text']};
            --ep-success-bg: {p['success_bg']};
            --ep-success-text: {p['success_text']};
            --ep-warn-bg: {p['warn_bg']};
            --ep-warn-text: {p['warn_text']};
            --ep-danger-bg: {p['danger_bg']};
            --ep-danger-text: {p['danger_text']};
        }}

        html, body, [class*="css"] {{
            font-family: 'Inter', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif;
        }}

        .stApp {{
            background-color: var(--ep-bg);
            color: var(--ep-text);
        }}

        header[data-testid="stHeader"] {{
            background-color: var(--ep-bg);
        }}

        .block-container {{
            padding-top: 2.75rem;
            padding-bottom: 2.5rem;
            max-width: 1320px;
        }}

        /* Sidebar */
        section[data-testid="stSidebar"] {{
            background-color: var(--ep-sidebar-bg);
            border-right: 1px solid var(--ep-sidebar-border);
        }}
        section[data-testid="stSidebar"] * {{
            color: var(--ep-text);
        }}
        section[data-testid="stSidebar"] .stButton > button {{
            width: 100%;
            justify-content: flex-start;
            text-align: left;
            border-radius: 8px;
            padding: 0.52rem 0.85rem;
            font-weight: 500;
            font-size: 0.9rem;
            border: 1px solid transparent;
            background-color: transparent;
            color: var(--ep-text);
            transition: background-color 0.15s ease, border-color 0.15s ease;
        }}
        section[data-testid="stSidebar"] .stButton > button:hover {{
            background-color: var(--ep-surface-alt);
            border-color: var(--ep-border);
        }}
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] {{
            background-color: var(--ep-accent-soft);
            color: var(--ep-accent-text);
            border: 1px solid var(--ep-accent);
            font-weight: 600;
        }}
        section[data-testid="stSidebar"] .stButton > button[kind="primary"] p {{
            color: var(--ep-accent-text);
        }}

        /* Main area buttons */
        .main .stButton > button[kind="primary"],
        .main .stFormSubmitButton > button,
        .main .stDownloadButton > button[kind="primary"] {{
            background-color: var(--ep-accent);
            color: #FFFFFF;
            border: 1px solid var(--ep-accent);
            border-radius: 8px;
            font-weight: 600;
            padding: 0.5rem 1.1rem;
        }}
        .main .stButton > button[kind="primary"]:hover,
        .main .stFormSubmitButton > button:hover {{
            background-color: var(--ep-accent-hover);
            border-color: var(--ep-accent-hover);
            color: #FFFFFF;
        }}
        .main .stButton > button[kind="primary"] p,
        .main .stFormSubmitButton > button p {{
            color: #FFFFFF;
        }}
        .main .stButton > button[kind="secondary"],
        .main .stDownloadButton > button {{
            background-color: var(--ep-surface);
            color: var(--ep-text);
            border: 1px solid var(--ep-border);
            border-radius: 8px;
            font-weight: 500;
        }}
        .main .stButton > button[kind="secondary"]:hover,
        .main .stDownloadButton > button:hover {{
            border-color: var(--ep-accent);
            color: var(--ep-accent);
        }}

        /* Inputs & selects */
        .stTextInput input,
        .stNumberInput input,
        .stDateInput input,
        .stTextArea textarea,
        div[data-baseweb="select"] > div {{
            background-color: var(--ep-surface) !important;
            color: var(--ep-text) !important;
            border-color: var(--ep-border) !important;
            border-radius: 8px !important;
        }}
        label, .stMarkdown p, .stMarkdown li, .stCaption, h1, h2, h3, h4 {{
            color: var(--ep-text);
        }}
        .stCaption, small {{
            color: var(--ep-muted) !important;
        }}

        /* Tabs */
        button[data-baseweb="tab"] {{
            color: var(--ep-muted);
            font-weight: 500;
        }}
        button[data-baseweb="tab"][aria-selected="true"] {{
            color: var(--ep-accent);
            font-weight: 600;
        }}

        /* Custom EventPilot Cards & Components */
        .ep-header {{
            display: flex;
            justify-content: space-between;
            align-items: flex-start;
            gap: 1rem;
            padding-bottom: 1rem;
            margin-bottom: 1.25rem;
            border-bottom: 1px solid var(--ep-border);
        }}
        .ep-header h1 {{
            margin: 0;
            font-size: 1.65rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            color: var(--ep-text);
        }}
        .ep-header p {{
            margin: 0.3rem 0 0 0;
            font-size: 0.93rem;
            color: var(--ep-muted);
        }}

        .ep-card {{
            background-color: var(--ep-surface);
            border: 1px solid var(--ep-border);
            border-radius: 12px;
            padding: 1.1rem 1.25rem;
            margin-bottom: 0.9rem;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
        }}
        .ep-kpi-card {{
            background-color: var(--ep-surface);
            border: 1px solid var(--ep-border);
            border-radius: 12px;
            padding: 1rem 1.15rem;
            height: 100%;
            box-shadow: 0 1px 2px rgba(15, 23, 42, 0.04);
        }}
        .ep-kpi-label {{
            font-size: 0.78rem;
            font-weight: 600;
            text-transform: uppercase;
            letter-spacing: 0.04em;
            color: var(--ep-muted);
            margin-bottom: 0.35rem;
        }}
        .ep-kpi-value {{
            font-size: 1.55rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            color: var(--ep-text);
            line-height: 1.2;
        }}
        .ep-kpi-sub {{
            font-size: 0.8rem;
            color: var(--ep-muted);
            margin-top: 0.3rem;
        }}
        .ep-kpi-sub.success {{ color: var(--ep-success-text); font-weight: 500; }}
        .ep-kpi-sub.warning {{ color: var(--ep-warn-text); font-weight: 500; }}
        .ep-kpi-sub.danger {{ color: var(--ep-danger-text); font-weight: 600; }}

        .ep-badge {{
            display: inline-block;
            padding: 0.2rem 0.6rem;
            border-radius: 999px;
            font-size: 0.75rem;
            font-weight: 600;
            line-height: 1.4;
            white-space: nowrap;
        }}
        .ep-badge.info {{ background-color: var(--ep-accent-soft); color: var(--ep-accent-text); }}
        .ep-badge.success {{ background-color: var(--ep-success-bg); color: var(--ep-success-text); }}
        .ep-badge.warning {{ background-color: var(--ep-warn-bg); color: var(--ep-warn-text); }}
        .ep-badge.danger {{ background-color: var(--ep-danger-bg); color: var(--ep-danger-text); }}
        .ep-badge.neutral {{ background-color: var(--ep-surface-alt); color: var(--ep-muted); }}

        .ep-empty {{
            background-color: var(--ep-surface);
            border: 1px dashed var(--ep-border);
            border-radius: 14px;
            padding: 2.5rem 1.75rem;
            text-align: center;
            margin: 1rem 0;
        }}
        .ep-empty h3 {{
            margin: 0 0 0.45rem 0;
            font-size: 1.15rem;
            font-weight: 600;
            color: var(--ep-text);
        }}
        .ep-empty p {{
            margin: 0 auto;
            max-width: 520px;
            font-size: 0.92rem;
            color: var(--ep-muted);
        }}

        .ep-sidebar-brand {{
            padding: 0.25rem 0.25rem 0.9rem 0.25rem;
            border-bottom: 1px solid var(--ep-sidebar-border);
            margin-bottom: 0.85rem;
        }}
        .ep-sidebar-brand-title {{
            font-size: 1.2rem;
            font-weight: 700;
            letter-spacing: -0.02em;
            color: var(--ep-text);
        }}
        .ep-sidebar-brand-sub {{
            font-size: 0.78rem;
            color: var(--ep-muted);
            margin-top: 0.1rem;
        }}
        .ep-sidebar-meta {{
            background-color: var(--ep-surface-alt);
            border: 1px solid var(--ep-border);
            border-radius: 10px;
            padding: 0.7rem 0.8rem;
            font-size: 0.8rem;
            margin-top: 0.75rem;
        }}
        .ep-section-title {{
            font-size: 1.05rem;
            font-weight: 600;
            color: var(--ep-text);
            margin: 0.4rem 0 0.6rem 0;
        }}
    </style>
    """
    st.markdown(css, unsafe_allow_html=True)


def badge_html(text: str, tone: str = "info") -> str:
    return f"<span class='ep-badge {escape(tone)}'>{escape(str(text))}</span>"


def render_page_header(
    title: str,
    subtitle: str,
    badge_text: str | None = None,
    badge_tone: str = "info",
) -> None:
    right = badge_html(badge_text, badge_tone) if badge_text else ""
    st.markdown(
        f"""
        <div class="ep-header">
            <div>
                <h1>{escape(title)}</h1>
                <p>{escape(subtitle)}</p>
            </div>
            <div>{right}</div>
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_kpi_card(
    label: str,
    value: str,
    subtext: str = "",
    tone: str = "",
) -> None:
    sub_html = (
        f"<div class='ep-kpi-sub {escape(tone)}'>{escape(subtext)}</div>"
        if subtext
        else ""
    )
    st.markdown(
        f"""
        <div class="ep-kpi-card">
            <div class="ep-kpi-label">{escape(label)}</div>
            <div class="ep-kpi-value">{escape(value)}</div>
            {sub_html}
        </div>
        """,
        unsafe_allow_html=True,
    )


def render_empty_state(title: str, description: str) -> None:
    st.markdown(
        f"""
        <div class="ep-empty">
            <h3>{escape(title)}</h3>
            <p>{escape(description)}</p>
        </div>
        """,
        unsafe_allow_html=True,
    )


def style_plotly_figure(fig: go.Figure, theme_name: str, height: int = 340) -> go.Figure:
    """Apply consistent theme-matched styling to any Plotly chart."""
    p = get_palette(theme_name)
    fig.update_layout(
        height=height,
        paper_bgcolor="rgba(0,0,0,0)",
        plot_bgcolor="rgba(0,0,0,0)",
        font=dict(family="Inter, Segoe UI, sans-serif", color=p["text"], size=12),
        margin=dict(l=16, r=16, t=36, b=24),
        legend=dict(
            font=dict(color=p["text"], size=11),
            bgcolor="rgba(0,0,0,0)",
        ),
        xaxis=dict(gridcolor=p["grid"], zerolinecolor=p["grid"]),
        yaxis=dict(gridcolor=p["grid"], zerolinecolor=p["grid"]),
    )
    return fig


def render_event_selector(
    events: list[dict[str, Any]],
    key_prefix: str = "global",
) -> dict[str, Any] | None:
    """Render a consistent active-event selector bar across planning pages."""
    if not events:
        return None

    active_id = st.session_state.get("active_event_id")
    event_ids = [ev["id"] for ev in events]
    if active_id not in event_ids:
        active_id = event_ids[0]
        st.session_state["active_event_id"] = active_id

    labels = {
        ev["id"]: f"{ev['name']}  ·  {ev['category']} ({ev['location']}, {ev['event_date']})"
        for ev in events
    }
    selected_id = st.selectbox(
        "Active Event",
        options=event_ids,
        index=event_ids.index(active_id),
        format_func=lambda eid: labels[eid],
        key=f"{key_prefix}_event_selector",
    )
    if selected_id != st.session_state.get("active_event_id"):
        st.session_state["active_event_id"] = selected_id

    return next((ev for ev in events if ev["id"] == selected_id), events[0])
