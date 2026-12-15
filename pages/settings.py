"""Settings page: theme selector, free & paid API configuration (secret-safe), and DB utilities."""

from __future__ import annotations

import json

import streamlit as st

from config import (
    DEFAULT_LLM_MODELS,
    FREE_TIER_LLM_PROVIDERS,
    SUPPORTED_LLM_PROVIDERS,
    SUPPORTED_PLACES_PROVIDERS,
    THEMES,
    get_api_status,
)
from services.event_service import EventService
from utils.ui_theme import badge_html, navigate_to, render_page_header


def render_settings(service: EventService, theme_name: str) -> None:
    """Render the Settings page for visual theme, provider config, and database controls."""
    render_page_header(
        "Settings & Configuration",
        "Customize EventPilot's visual theme, choose free or paid API providers securely, and manage local SQLite data.",
    )

    # 1. Visual Theme Settings
    st.markdown("<div class='ep-section-title'>1. Appearance & Theme</div>", unsafe_allow_html=True)
    t_col1, t_col2 = st.columns([2, 3], vertical_alignment="center")
    with t_col1:
        selected_theme = st.radio(
            "Choose Visual Theme",
            options=THEMES,
            index=THEMES.index(theme_name) if theme_name in THEMES else 0,
            horizontal=True,
            key="settings_theme_radio",
        )
        if selected_theme != theme_name:
            service.db.set_setting("theme", selected_theme)
            st.session_state["theme"] = selected_theme
            st.rerun()
    with t_col2:
        st.caption(
            "EventPilot supports **Light**, **Dark**, and **Neutral Professional** SaaS themes. "
            "Your preference is saved in SQLite and automatically restored on app restart."
        )

    st.divider()

    # 2. Free & Paid API Provider Configuration (Secret-safe!)
    st.markdown("<div class='ep-section-title'>2. Free & Paid API Configuration</div>", unsafe_allow_html=True)

    saved_provider = service.db.get_setting("llm_provider") or get_api_status()["llm_provider"]
    saved_model = service.db.get_setting("llm_model") or ""
    saved_places = service.db.get_setting("places_provider") or get_api_status()["places_provider"]
    status = get_api_status(saved_provider, saved_places)

    s1, s2 = st.columns(2)
    with s1:
        st.markdown(
            f"""
            <div class="ep-card">
                <div style="font-weight:600; margin-bottom:0.5rem;">Built-In Free APIs (Zero Key Required)</div>
                <div style="font-size:0.87rem; line-height:1.85;">
                    OpenStreetMap Places (Nominatim + Overpass): {badge_html('Active (100% Free)', 'success')}<br/>
                    Open-Meteo Weather Forecast: {badge_html('Active (100% Free)' if status['weather_api_enabled'] else 'Disabled', 'success' if status['weather_api_enabled'] else 'neutral')}<br/>
                    Ollama Local LLM ({status['ollama_base_url']}): {badge_html('100% Free Local', 'info')}
                </div>
                <hr style="margin:0.65rem 0; border-color:var(--ep-border);" />
                <div style="font-weight:600; margin-bottom:0.45rem;">API Key Credentials Status (from .env)</div>
                <div style="font-size:0.86rem; line-height:1.85;">
                    Google Gemini (Free Tier): {badge_html('Configured' if status['gemini_key_set'] else 'Not Set', 'success' if status['gemini_key_set'] else 'neutral')}<br/>
                    Groq (Free Tier Llama 3.3): {badge_html('Configured' if status['groq_key_set'] else 'Not Set', 'success' if status['groq_key_set'] else 'neutral')}<br/>
                    OpenRouter (Free :free Models): {badge_html('Configured' if status['openrouter_key_set'] else 'Not Set', 'success' if status['openrouter_key_set'] else 'neutral')}<br/>
                    Hugging Face Router (Free Tier): {badge_html('Configured' if status['huggingface_key_set'] else 'Not Set', 'success' if status['huggingface_key_set'] else 'neutral')}<br/>
                    OpenAI API Key: {badge_html('Configured' if status['openai_key_set'] else 'Not Set', 'success' if status['openai_key_set'] else 'neutral')}<br/>
                    Google Maps / Places Key (Optional): {badge_html('Configured' if status['google_maps_configured'] else 'Not Set', 'success' if status['google_maps_configured'] else 'neutral')}
                </div>
                <div style="font-size:0.77rem; color:var(--ep-muted); margin-top:0.55rem;">
                    API keys are read strictly from <code>.env</code> / OS environment variables and are never exposed in UI or logs.
                </div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    with s2:
        with st.form("provider_settings_form"):
            st.markdown("**Active Provider Preferences**")
            chosen_provider = st.selectbox(
                "LLM Provider",
                options=SUPPORTED_LLM_PROVIDERS,
                index=SUPPORTED_LLM_PROVIDERS.index(saved_provider)
                if saved_provider in SUPPORTED_LLM_PROVIDERS
                else 0,
                format_func=lambda p: f"{p} — {FREE_TIER_LLM_PROVIDERS[p]}" if p in FREE_TIER_LLM_PROVIDERS else p,
                help="Free-tier options: gemini, groq, openrouter, huggingface, ollama. Choose 'fallback' for offline rule-based mode.",
            )
            default_hint = DEFAULT_LLM_MODELS.get(chosen_provider, "")
            chosen_model = st.text_input(
                "Model Override (Optional)",
                value=saved_model,
                placeholder=f"Leave blank for default: {default_hint}",
            )

            places_labels = {
                "auto": "auto — Google Places if key set, else FREE OpenStreetMap",
                "openstreetmap": "openstreetmap — 100% Free Live Places (No API Key)",
                "google": "google — Google Places API (requires GOOGLE_MAPS_API_KEY)",
                "sample": "sample — Offline clearly labeled sample archetypes only",
            }
            chosen_places = st.selectbox(
                "Venue & Vendor Places Provider",
                options=SUPPORTED_PLACES_PROVIDERS,
                index=SUPPORTED_PLACES_PROVIDERS.index(saved_places)
                if saved_places in SUPPORTED_PLACES_PROVIDERS
                else 0,
                format_func=lambda p: places_labels.get(p, p),
            )

            if st.form_submit_button("Save Provider Preferences", type="primary"):
                service.db.set_setting("llm_provider", chosen_provider)
                service.db.set_setting("llm_model", chosen_model.strip())
                service.db.set_setting("places_provider", chosen_places)
                st.success(
                    f"Saved preferences: LLM = **{chosen_provider}**, Places = **{chosen_places}**."
                )
                st.rerun()

    with st.expander("Free API Quick-Start Guide (No Credit Card Required)"):
        st.markdown(
            """
            **Works automatically with ZERO keys:**
            - **OpenStreetMap (Nominatim + Overpass)** for real local venue & vendor search (`PLACES_PROVIDER=auto` or `openstreetmap`).
            - **Open-Meteo** for live 15-day event weather forecasts (`ENABLE_WEATHER_API=true`).

            **Free-Tier AI LLM Options (copy one into your `.env` file):**
            """
        )
        st.code(
            "# Option A: Google Gemini Free Tier (https://aistudio.google.com/apikey)\n"
            "LLM_PROVIDER=gemini\n"
            "GEMINI_API_KEY=your_free_gemini_key\n\n"
            "# Option B: Groq Free Tier - Fast Llama 3.3 (https://console.groq.com/keys)\n"
            "LLM_PROVIDER=groq\n"
            "GROQ_API_KEY=your_free_groq_key\n\n"
            "# Option C: OpenRouter Free Models (https://openrouter.ai/keys)\n"
            "LLM_PROVIDER=openrouter\n"
            "OPENROUTER_API_KEY=your_free_openrouter_key\n"
            "LLM_MODEL=meta-llama/llama-3.3-70b-instruct:free\n\n"
            "# Option D: Hugging Face Free Tier (https://huggingface.co/settings/tokens)\n"
            "LLM_PROVIDER=huggingface\n"
            "HUGGINGFACE_API_KEY=your_free_hf_token\n\n"
            "# Option E: 100% Free Local Ollama (no key needed — run `ollama pull llama3.1`)\n"
            "LLM_PROVIDER=ollama\n"
            "OLLAMA_BASE_URL=http://localhost:11434/v1\n",
            language="bash",
        )

    st.divider()

    # 3. Database & Demo Data Management
    st.markdown("<div class='ep-section-title'>3. Local SQLite Storage & Demo Data</div>", unsafe_allow_html=True)
    events = service.db.list_events()
    st.caption(f"SQLite Database Path: `{status['db_path']}` · Saved Events: **{len(events)}**")

    d1, d2, d3 = st.columns(3)
    with d1:
        if st.button("🎂 Load Sample Birthday Event", use_container_width=True, key="settings_load_sample"):
            with st.spinner("Generating clearly labeled sample birthday event..."):
                sample = service.create_sample_birthday_event()
            st.success(f"Sample event '{sample['name']}' created and saved!")
            navigate_to("AI Event Planner", event_id=sample["id"])

    with d2:
        export_json = json.dumps(events, indent=2, ensure_ascii=False).encode("utf-8")
        st.download_button(
            "⬇️ Export All Events (JSON)",
            data=export_json,
            file_name="eventpilot_events_backup.json",
            mime="application/json",
            use_container_width=True,
            disabled=len(events) == 0,
        )

    with d3:
        confirm_reset = st.checkbox("Confirm delete all events", key="settings_confirm_reset")
        if st.button(
            "🗑️ Clear Database",
            use_container_width=True,
            disabled=not confirm_reset or len(events) == 0,
            key="settings_reset_db",
        ):
            service.db.clear_all_events()
            st.session_state.pop("active_event_id", None)
            st.success("All saved events have been cleared from SQLite.")
            st.rerun()
