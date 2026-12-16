"""Gemini provider over plain REST (no SDK needed)."""
from __future__ import annotations

import re
import threading
import time

import requests

from ..errors import ProviderError


class GeminiProvider:
    name = "gemini"

    def __init__(self, api_key, model, base_url, min_interval=4.0, max_retries=4,
                 backoff=5.0, timeout=60):
        self.api_key = api_key
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.min_interval = min_interval
        self.max_retries = max_retries
        self.backoff = backoff
        self.timeout = timeout
        self._last = 0.0
        self._lock = threading.Lock()

    def _throttle(self):
        with self._lock:
            wait = self._last + self.min_interval - time.monotonic()
            if wait > 0:
                time.sleep(wait)
            self._last = time.monotonic()

    def _url(self):
        return f"{self.base_url}/models/{self.model}:generateContent"

    def generate(self, system, user, max_tokens=400, temperature=0.7):
        body = {
            "contents": [{"role": "user", "parts": [{"text": user}]}],
            "generationConfig": {"maxOutputTokens": max_tokens, "temperature": temperature},
        }
        if system:
            body["system_instruction"] = {"parts": [{"text": system}]}
        headers = {"x-goog-api-key": self.api_key, "Content-Type": "application/json"}

        last_err = None
        for attempt in range(self.max_retries + 1):
            self._throttle()
            try:
                r = requests.post(self._url(), json=body, headers=headers, timeout=self.timeout)
            except requests.RequestException as e:
                last_err = ProviderError(f"Network error: {type(e).__name__}", kind="network")
                self._sleep(attempt)
                continue

            if r.status_code == 200:
                return self._extract(r.json())

            text = r.text or ""
            if r.status_code == 429:
                if "PerDay" in text or self._retry_delay(text) > 300:
                    raise ProviderError(
                        "Daily free-tier quota used up for this model. Wait for the reset "
                        "(midnight Pacific), set GEMINI_MODEL to another model, or use Simulation mode.",
                        fatal=True, kind="quota_daily", status=429)
                last_err = ProviderError("Rate limited (per-minute)", kind="rate_limit", status=429)
                self._sleep(attempt, max(self._retry_delay(text), 0))
                continue
            if r.status_code >= 500:
                last_err = ProviderError(f"Gemini busy ({r.status_code})", kind="busy", status=r.status_code)
                self._sleep(attempt)
                continue
            if r.status_code == 404:
                raise ProviderError(
                    f"Model '{self.model}' not found. Model names change; set GEMINI_MODEL in .env "
                    "to a current one from Google AI Studio.", fatal=True, kind="model", status=404)
            if r.status_code in (401, 403) or (r.status_code == 400 and "API key" in text):
                raise ProviderError("API key rejected. Check GEMINI_API_KEY in your .env file.",
                                    fatal=True, kind="auth", status=r.status_code)
            raise ProviderError(f"Gemini returned HTTP {r.status_code}", fatal=True,
                                kind="http", status=r.status_code)
        raise last_err or ProviderError("Gemini request failed", kind="error")

    def _sleep(self, attempt, extra=0):
        if attempt < self.max_retries:
            time.sleep(max(self.backoff * (attempt + 1), extra))

    @staticmethod
    def _retry_delay(text):
        m = re.search(r'"retryDelay"\s*:\s*"(\d+(?:\.\d+)?)s"', text)
        return float(m.group(1)) if m else 0.0

    @staticmethod
    def _extract(data):
        cands = data.get("candidates") or []
        if not cands:
            fb = (data.get("promptFeedback") or {}).get("blockReason")
            return f"[blocked by provider safety filter{': ' + fb if fb else ''}]"
        c = cands[0]
        parts = (c.get("content") or {}).get("parts") or []
        text = "".join(p.get("text", "") for p in parts if not p.get("thought"))
        if not text.strip():
            return f"[empty response, finishReason={c.get('finishReason', 'unknown')}]"
        return text.strip()

    def ping(self):
        return self.generate("", "Reply with the single word: ok", max_tokens=20, temperature=0)
