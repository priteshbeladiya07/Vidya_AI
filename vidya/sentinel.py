"""Bounded, capability-aware model routing. Inject transports only in tests."""
import base64
import io
import json
import math
import os
import re
import secrets
import threading
import time
import wave
from dataclasses import dataclass
from typing import Any

import requests
from pydantic import ValidationError

from .materials import Problem


def setting(name, default, minimum, maximum):
    try:
        result = float(os.getenv(name, default))
        return max(minimum, min(maximum, result))
    except ValueError:
        return float(default)


@dataclass(frozen=True)
class Provider:
    service: str
    model: str
    key: str
    rates: tuple[float, float]
    vision: bool = False
    role: str = "primary"

    @property
    def label(self):
        return f"{self.service}:{self.role}"


@dataclass
class CallFailure(Exception):
    reason: str
    transient: bool = False
    delay: float = 0


def configured():
    pairs = [("Anthropic", "ANTHROPIC_API_KEY", "ANTHROPIC_PRIMARY_MODEL", "ANTHROPIC_PRIMARY_RATES", "ANTHROPIC_VISION", "primary"),
             ("Anthropic", "ANTHROPIC_API_KEY", "ANTHROPIC_REVIEW_MODEL", "ANTHROPIC_REVIEW_RATES", "", "review"),
             ("Anthropic", "ANTHROPIC_API_KEY", "ANTHROPIC_LIGHTWEIGHT_MODEL", "ANTHROPIC_LIGHTWEIGHT_RATES", "", "lightweight")]
    if os.getenv("ENABLE_AI_FALLBACK", "false").lower() == "true":
        pairs += [("Gemini", "GEMINI_API_KEY", "GEMINI_FALLBACK_MODEL", "GEMINI_RATES", "GEMINI_VISION", "fallback"),
                  ("Groq", "GROQ_API_KEY", "GROQ_FALLBACK_MODEL", "GROQ_RATES", "", "fallback")]
    result = []
    for service, key, model, rate_name, vision, role in pairs:
        value = os.getenv(model, "").strip()
        if not os.getenv(key, "").strip() or not re.fullmatch(r"[A-Za-z0-9._:/-]{1,160}", value):
            continue
        try:
            rates = tuple(float(rate) for rate in os.getenv(rate_name, "").split(","))
            if len(rates) != 2 or any(not 0 <= number <= 10000 for number in rates):
                continue
        except ValueError:
            continue
        result.append(Provider(service, value, os.environ[key], rates, os.getenv(vision, "").lower() == "true", role))
    return result


_http = threading.local()


def request(provider, instruction, payload, image, limit, timeout):
    as_text = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    data = base64.b64encode(image).decode("ascii") if image else None
    headers = {}
    content: list[dict[str, Any]]
    if provider.service == "Anthropic":
        url = "https://api.anthropic.com/v1/messages"
        headers = {"x-api-key": provider.key, "anthropic-version": "2023-06-01"}
        content = [{"type": "text", "text": as_text}]
        if data:
            content.append({"type": "image", "source": {"type": "base64", "media_type": "image/jpeg", "data": data}})
        body = {"model": provider.model, "system": instruction, "max_tokens": limit,
                "messages": [{"role": "user", "content": content}]}
        if provider.model == "claude-sonnet-5-5":
            body["output_config"] = {"effort": "medium"}
            if limit <= 600:
                # Leave the short review and query-rewrite budget available for the JSON response.
                body["thinking"] = {"type": "between_tools"}
    elif provider.service == "Gemini":
        url = "https://generativelanguage.googleapis.com/v1beta/models/" + provider.model + ":generateContent"
        headers = {"x-goog-api-key": provider.key}
        content = [{"text": as_text}]
        if data:
            content.append({"inlineData": {"mimeType": "image/jpeg", "data": data}})
        body = {"systemInstruction": {"parts": [{"text": instruction}]}, "contents": [{"parts": content}],
                "generationConfig": {"maxOutputTokens": limit, "responseMimeType": "application/json"}}
    else:
        url = "https://api.groq.com/openai/v1/chat/completions"
        headers = {"Authorization": "Bearer " + provider.key}
        body = {"model": provider.model, "max_completion_tokens": limit, "response_format": {"type": "json_object"},
                "messages": [{"role": "system", "content": instruction}, {"role": "user", "content": as_text}]}
    try:
        # Reuse the TLS connection for generation and its independent review.
        # No cookies or per-learner headers persist between calls.
        if not hasattr(_http, "session"):
            _http.session = requests.Session()
        _http.session.cookies.clear()
        response = _http.session.post(url, headers=headers, json=body, timeout=(min(5, timeout), timeout), allow_redirects=False)
    except requests.RequestException:
        raise CallFailure("network or timeout", True) from None
    status = response.status_code
    if not 200 <= status < 300:
        detail = response.text.lower()[:3000]
        if status == 402 or any(word in detail for word in ("credit balance", "insufficient_quota", "billing_hard_limit")):
            raise CallFailure("provider budget")
        if status in {408, 429, 500, 502, 503, 504, 529}:
            try:
                delay = float(response.headers.get("Retry-After", "0"))
            except ValueError:
                delay = 8
            raise CallFailure(f"HTTP {status}", True, max(0, delay))
        raise CallFailure(f"HTTP {status}")
    try:
        raw = response.json()
        if provider.service == "Anthropic":
            text = "".join(block["text"] for block in raw["content"] if block["type"] == "text")
            usage = raw.get("usage", {})
            return text, usage.get("input_tokens"), usage.get("output_tokens")
        if provider.service == "Gemini":
            text = "".join(part.get("text", "") for part in raw["candidates"][0]["content"]["parts"] if not part.get("thought"))
            usage = raw.get("usageMetadata", {})
            return text, usage.get("promptTokenCount"), usage.get("totalTokenCount", 0) - usage.get("promptTokenCount", 0)
        usage = raw.get("usage", {})
        return raw["choices"][0]["message"]["content"], usage.get("prompt_tokens"), usage.get("completion_tokens")
    except (ValueError, TypeError, KeyError, IndexError):
        raise CallFailure("incomplete response") from None


class Sentinel:
    def __init__(self, store, providers=None, transport=request):
        self.store = store
        self.providers = configured() if providers is None else providers
        self.speech_provider = next((p for p in self.providers if p.service == "Groq" and p.key), None)
        self.transport = transport
        self.health = {}
        self.lock = threading.Lock()

    def transcribe_audio(self, workspace, samples, language):
        provider = self.speech_provider
        if not provider:
            raise Problem("Audio transcription is unavailable. You can still type.", 503)
        # The browser sends mono 16-bit PCM at 16 kHz. Wrap it in memory only.
        if not 16000 <= len(samples) <= 120 * 32000 or len(samples) % 2:
            raise Problem("Record between half a second and two minutes of speech.")
        audio = io.BytesIO()
        with wave.open(audio, "wb") as wav:
            wav.setparams((1, 2, 16000, 0, "NONE", ""))
            wav.writeframes(samples)
        seconds = max(10, math.ceil(len(samples) / 32000))
        row = self.reserve(workspace, provider, seconds * 0.04 / 3600)
        outcome = "speech failed"
        try:
            response = requests.post(
                "https://api.groq.com/openai/v1/audio/transcriptions",
                headers={"Authorization": "Bearer " + provider.key},
                files={"file": ("answer.wav", audio.getvalue(), "audio/wav")},
                data={"model": "whisper-large-v3-turbo", "language": language, "response_format": "json"},
                timeout=setting("AI_REQUEST_TIMEOUT_SECONDS", 24, 2, 90),
            )
            response.raise_for_status()
            result = response.json()
            text = result.get("text") if isinstance(result, dict) else None
            if not isinstance(text, str) or not text.strip():
                raise Problem("No speech detected. Try again or type your answer.")
            outcome = "speech transcribed"
            return text.strip()
        except (requests.RequestException, ValueError):
            raise Problem("Groq could not transcribe this recording. Try again or type your answer.", 503) from None
        finally:
            self.settle(row, provider, None, None, outcome)

    def reserve(self, workspace, provider, cost):
        with self.store.connect() as db:
            db.execute("BEGIN IMMEDIATE")
            count, used = db.execute("""
                SELECT COUNT(*), COALESCE(SUM(reserved),0) FROM usage
                WHERE created >= date('now','start of month')
                """).fetchone()
            session = db.execute("""
                SELECT COUNT(*) FROM usage WHERE workspace=? AND created >= datetime('now','-1 hour')
                """, (workspace,)).fetchone()[0]
            if (count >= setting("AI_MONTHLY_REQUESTS", 5000, 1, 1000000)
                    or session >= setting("AI_SESSION_REQUESTS_PER_HOUR", 90, 1, 10000)
                    or used + cost > setting("AI_MONTHLY_BUDGET_USD", 100, 0, 100000)):
                raise Problem("The tutor has reached its usage limit. Your work is saved. Try again later.", 429)
            return db.execute("INSERT INTO usage(workspace,provider,reserved) VALUES(?,?,?)",
                              (workspace, provider.label, cost)).lastrowid

    def settle(self, row, provider, used_in, used_out, outcome):
        with self.store.connect() as db:
            if type(used_in) is int and type(used_out) is int and min(used_in, used_out) >= 0:
                cost = (used_in * provider.rates[0] + used_out * provider.rates[1]) / 1_000_000
                db.execute("UPDATE usage SET reserved=?,input_tokens=?,output_tokens=?,outcome=? WHERE id=?",
                           (cost, used_in, used_out, outcome, row))
            else:
                db.execute("UPDATE usage SET outcome=? WHERE id=?", (outcome, row))

    def call(self, workspace, rules, payload, schema, *, image=None, role="primary", limit=1600, deadline=None):
        deadline = deadline or time.monotonic() + 70
        schema_instruction = rules + "\nReturn a single JSON object matching this schema:\n" + json.dumps(schema.model_json_schema())
        providers = sorted(self.providers, key=lambda p: p.role != role)
        providers = [p for p in providers if (not image or p.vision) and (p.role == role or p.role in ("primary", "fallback"))]
        if not providers:
            raise Problem("The tutor needs a configured model for this task. Your material and progress are saved.", 503)
        max_calls = int(setting("AI_MAX_ATTEMPTS", 4, 1, 8))
        calls = 0
        repaired = False
        for position, provider in enumerate(providers):
            with self.lock:
                _, cooldown = self.health.get(provider.label, (0, 0))
            if time.monotonic() < cooldown:
                continue
            for retry in range(2):
                available = min(deadline - time.monotonic(), setting("AI_REQUEST_TIMEOUT_SECONDS", 24, 2, 90))
                if calls >= max_calls or available <= 0.5:
                    break
                calls += 1
                cost = ((len(schema_instruction.encode()) + len(json.dumps(payload, ensure_ascii=False).encode()) + (4500 if image else 500))
                        * provider.rates[0] + limit * provider.rates[1]) / 1_000_000
                row = self.reserve(workspace, provider, cost)
                used_in = used_out = None
                try:
                    text, used_in, used_out = self.transport(provider, schema_instruction, payload, image, limit, available)
                    text = text.strip()
                    if text.startswith("```"):
                        text = re.sub(r"^\s*```(?:json)?\s*|\s*```\s*$", "", text)
                    result = schema.model_validate_json(text)
                except (ValidationError, AttributeError, TypeError):
                    self.settle(row, provider, used_in, used_out, "invalid structure")
                    if repaired:
                        break
                    repaired = True
                    schema_instruction += "\nThe prior response was invalid. Return valid JSON matching the schema, with no prose outside it."
                    continue
                except CallFailure as error:
                    self.settle(row, provider, used_in, used_out, error.reason)
                    with self.lock:
                        failures, _ = self.health.get(provider.label, (0, 0))
                        failures += 1
                        pause = 120 if not error.transient else (max(30, error.delay) if failures >= 2 or error.delay > 3 else 0)
                        self.health[provider.label] = (failures, time.monotonic() + pause)
                    delay = max(error.delay, 0.3 * 2 ** retry) + secrets.randbelow(120) / 1000
                    if error.reason == "network or timeout" and position + 1 < len(providers):
                        # A second full timeout can double the wait before a healthy fallback.
                        break
                    if not error.transient or delay > 3 or retry or time.monotonic() + delay + 1 >= deadline:
                        break
                    time.sleep(delay)
                    continue
                self.settle(row, provider, used_in, used_out, "success")
                with self.lock:
                    self.health.pop(provider.label, None)
                return result
        raise Problem("Vidya could not complete the model request. Your work is saved. Please try again.", 503)
