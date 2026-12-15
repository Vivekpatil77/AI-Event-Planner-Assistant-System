"""Configurable LLM API service with free-tier & local provider support and graceful fallback.

Supported providers:
- gemini (Google AI Studio — free tier available)
- groq (GroqCloud — free tier available)
- openrouter (OpenRouter — free `:free` models available)
- huggingface (Hugging Face Inference Router — free tier available)
- ollama (100% free local LLM — no API key needed)
- openai (OpenAI API)
- openai_compatible (Custom OpenAI-compatible endpoint)
- fallback (Deterministic rule-based engine)
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

import requests

from config import (
    get_active_llm_model,
    get_active_llm_provider,
    get_llm_api_key,
    get_llm_timeout,
    get_ollama_base_url,
    get_openai_base_url,
    is_llm_configured,
)
from utils.helpers import extract_json_from_text


@dataclass
class LLMResponse:
    """Standardized response envelope from LLM calls."""

    content: str = ""
    parsed_json: Any = None
    provider: str = "fallback"
    model: str = "rule-based-engine"
    used_fallback: bool = True
    error: str | None = None


class LLMService:
    """Provider-agnostic LLM client that fails gracefully without crashing."""

    def __init__(
        self,
        provider: str | None = None,
        model: str | None = None,
        timeout: int | None = None,
    ) -> None:
        self.provider = get_active_llm_provider(provider)
        self.model = get_active_llm_model(self.provider, model)
        self.timeout = timeout if timeout is not None else get_llm_timeout()

    def is_available(self) -> bool:
        """Return True if an external or local LLM provider is configured and enabled."""
        return is_llm_configured(self.provider)

    def _call_openai_style(
        self,
        base_url: str,
        api_key: str,
        messages: list[dict[str, str]],
        temperature: float,
        json_mode: bool,
        extra_headers: dict[str, str] | None = None,
    ) -> str:
        url = f"{base_url.rstrip('/')}/chat/completions"
        headers = {"Content-Type": "application/json"}
        if api_key:
            headers["Authorization"] = f"Bearer {api_key}"
        if extra_headers:
            headers.update(extra_headers)

        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "temperature": temperature,
        }
        if json_mode and self.provider in ("openai", "groq", "ollama"):
            payload["response_format"] = {"type": "json_object"}

        resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
        if resp.status_code >= 400:
            raise RuntimeError(f"LLM API returned HTTP {resp.status_code}.")

        data = resp.json()
        choices = data.get("choices") or []
        if not choices:
            raise RuntimeError("LLM API returned no response choices.")
        content = choices[0].get("message", {}).get("content", "")
        if not content or not str(content).strip():
            raise RuntimeError("LLM API returned empty content.")
        return str(content).strip()

    def _call_gemini(
        self,
        api_key: str,
        system_prompt: str,
        messages: list[dict[str, str]],
        temperature: float,
        json_mode: bool,
    ) -> str:
        url = (
            f"https://generativelanguage.googleapis.com/v1beta/models/"
            f"{self.model}:generateContent"
        )
        headers = {
            "Content-Type": "application/json",
            "x-goog-api-key": api_key,
        }

        contents: list[dict[str, Any]] = []
        for msg in messages:
            role = "model" if msg["role"] == "assistant" else "user"
            contents.append({"role": role, "parts": [{"text": msg["content"]}]})

        generation_config: dict[str, Any] = {"temperature": temperature}
        if json_mode:
            generation_config["responseMimeType"] = "application/json"

        payload: dict[str, Any] = {
            "systemInstruction": {"parts": [{"text": system_prompt}]},
            "contents": contents,
            "generationConfig": generation_config,
        }

        resp = requests.post(url, headers=headers, json=payload, timeout=self.timeout)
        if resp.status_code >= 400:
            raise RuntimeError(f"Gemini API returned HTTP {resp.status_code}.")

        data = resp.json()
        candidates = data.get("candidates") or []
        if not candidates:
            raise RuntimeError("Gemini API returned no candidates.")
        parts = candidates[0].get("content", {}).get("parts") or []
        text = "".join(str(p.get("text", "")) for p in parts).strip()
        if not text:
            raise RuntimeError("Gemini API returned empty text.")
        return text

    def _invoke(
        self,
        system_prompt: str,
        user_prompt: str,
        history: list[dict[str, str]] | None = None,
        temperature: float = 0.3,
        json_mode: bool = False,
    ) -> LLMResponse:
        if not self.is_available():
            return LLMResponse(
                provider=self.provider,
                model=self.model,
                used_fallback=True,
                error="LLM API credentials are not configured; using rule-based fallback.",
            )

        api_key = get_llm_api_key(self.provider)
        conversation: list[dict[str, str]] = []
        if history:
            for msg in history[-8:]:
                role = msg.get("role", "user")
                if role in ("user", "assistant"):
                    conversation.append({"role": role, "content": str(msg.get("content", ""))})
        conversation.append({"role": "user", "content": user_prompt})

        try:
            messages = [{"role": "system", "content": system_prompt}] + conversation
            if self.provider == "openai":
                raw_text = self._call_openai_style(
                    "https://api.openai.com/v1", api_key, messages, temperature, json_mode
                )
            elif self.provider == "groq":
                raw_text = self._call_openai_style(
                    "https://api.groq.com/openai/v1", api_key, messages, temperature, json_mode
                )
            elif self.provider == "openrouter":
                raw_text = self._call_openai_style(
                    "https://openrouter.ai/api/v1",
                    api_key,
                    messages,
                    temperature,
                    json_mode,
                    extra_headers={
                        "HTTP-Referer": "http://localhost:8501",
                        "X-Title": "EventPilot AI Event Planner",
                    },
                )
            elif self.provider == "huggingface":
                raw_text = self._call_openai_style(
                    "https://router.huggingface.co/v1",
                    api_key,
                    messages,
                    temperature,
                    json_mode,
                )
            elif self.provider == "ollama":
                raw_text = self._call_openai_style(
                    get_ollama_base_url(),
                    "",
                    messages,
                    temperature,
                    json_mode,
                )
            elif self.provider == "openai_compatible":
                base_url = get_openai_base_url()
                if not base_url:
                    raise RuntimeError("OPENAI_BASE_URL is not configured.")
                raw_text = self._call_openai_style(
                    base_url, api_key, messages, temperature, json_mode
                )
            elif self.provider == "gemini":
                raw_text = self._call_gemini(
                    api_key, system_prompt, conversation, temperature, json_mode
                )
            else:
                return LLMResponse(
                    provider="fallback",
                    model="rule-based-engine",
                    used_fallback=True,
                    error="Rule-based fallback mode selected.",
                )

            parsed = None
            if json_mode:
                parsed = extract_json_from_text(raw_text)

            return LLMResponse(
                content=raw_text,
                parsed_json=parsed,
                provider=self.provider,
                model=self.model,
                used_fallback=False,
                error=None,
            )
        except requests.Timeout:
            return LLMResponse(
                provider=self.provider,
                model=self.model,
                used_fallback=True,
                error=f"LLM request timed out after {self.timeout}s; switched to rule-based fallback.",
            )
        except requests.RequestException:
            return LLMResponse(
                provider=self.provider,
                model=self.model,
                used_fallback=True,
                error="Network error reaching LLM API; switched to rule-based fallback.",
            )
        except Exception as exc:
            return LLMResponse(
                provider=self.provider,
                model=self.model,
                used_fallback=True,
                error=f"LLM response unavailable ({exc}); switched to rule-based fallback.",
            )

    def generate_json(
        self,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.25,
    ) -> LLMResponse:
        """Request a structured JSON response from the configured LLM."""
        return self._invoke(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            json_mode=True,
        )

    def generate_text(
        self,
        system_prompt: str,
        user_prompt: str,
        history: list[dict[str, str]] | None = None,
        temperature: float = 0.4,
    ) -> LLMResponse:
        """Request a natural-language response from the configured LLM."""
        return self._invoke(
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            history=history,
            temperature=temperature,
            json_mode=False,
        )
