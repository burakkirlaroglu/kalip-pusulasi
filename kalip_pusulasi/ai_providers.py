"""Pluggable AI context-analysis providers for Subtitle Study Mode.

This is a separate, newer boundary from ai_analysis.py (which still backs the
simple offline stub used by the Bağlamlar/ContextWindow "AI ile açıkla"
button). This module implements the real multi-provider architecture:
OpenAI, Anthropic, and local Ollama, selected explicitly by the user and
never silently substituted for one another.

No network call anywhere in this module runs automatically. `analyze()` is
only ever invoked in direct response to an explicit user action (a button
click in Study Mode). Nothing here reads matching, storage, or occurrence
code, and nothing in those layers imports this module.

Secrets are read only from the runtime environment (populated from `.env` by
python-dotenv at app startup, see app.run()). Nothing here writes a key to
disk, logs it, or includes it in an error message.
"""
from __future__ import annotations

import hashlib
import json
import os
from dataclasses import dataclass, field
from typing import Protocol

from PySide6.QtCore import QObject, Signal, Slot

CONTEXT_PROMPT_VERSION = "v3"

DEFAULT_OPENAI_MODEL = "gpt-4o-mini"
DEFAULT_ANTHROPIC_MODEL = "claude-3-5-haiku-latest"
DEFAULT_OLLAMA_MODEL = "llama3.1"

_RESULT_KEYS = (
    "contextual_meaning",
    "grammar_role",
    "pattern_or_type",
    "explanation_tr",
    "confusion_note",
)


@dataclass(frozen=True)
class ContextAnalysisRequest:
    """A frozen snapshot of the occurrence that produced a learning hit.

    Built once, at the moment the hit is displayed — never recomputed from
    "whatever subtitle is live" at the time the user clicks the AI button,
    since the user may keep reading a card long after the subtitle stream
    has moved on.

    `match_start`/`match_end` are the exact character span of the matched
    occurrence inside `current_subtitle`, taken directly from the existing
    matcher's `Match` result (core.find_matches) — never recomputed here.
    They default to -1 when unavailable (e.g. an older in-memory snapshot
    built before this field existed), which callers must treat as "no
    reliable span" rather than guessing a span from `target` alone — the
    canonical term and the actual matched text can legitimately differ
    (aliases, inflections, phrase variants).
    """

    target: str
    previous_subtitle: str
    current_subtitle: str
    next_subtitle: str
    match_start: int = -1
    match_end: int = -1

    @property
    def matched_text(self) -> str:
        if self.match_start < 0 or self.match_end <= self.match_start:
            return ""
        return self.current_subtitle[self.match_start:self.match_end]


@dataclass
class AIExample:
    english: str
    turkish: str = ""


@dataclass
class AIAnalysisResult:
    contextual_meaning: str
    grammar_role: str = ""
    pattern_or_type: str = ""
    explanation_tr: str = ""
    confusion_note: str = ""
    examples: list[AIExample] = field(default_factory=list)


class AIProviderError(Exception):
    """Configuration problem or provider call failure. Messages shown to the
    user must never include secret values (keys, auth headers)."""


class AIProvider(Protocol):
    name: str

    def analyze_context(self, request: ContextAnalysisRequest) -> AIAnalysisResult: ...


def build_prompt(request: ContextAnalysisRequest) -> str:
    matched_text = request.matched_text
    show_actual_match = bool(matched_text) and matched_text.strip().casefold() != request.target.strip().casefold()
    actual_match_block = (
        f"ACTUAL MATCH IN SUBTITLE:\n{matched_text}\n\n" if show_actual_match else ""
    )
    analyze_line = (
        "Analyze the TARGET CARD as it is actually used (the ACTUAL MATCH form) in the CURRENT SUBTITLE.\n\n"
        if show_actual_match
        else "Analyze only the TARGET as it is used in the CURRENT SUBTITLE.\n\n"
    )
    return (
        "You are helping a Turkish learner understand English in context.\n\n"
        f"TARGET CARD:\n{request.target}\n\n"
        f"{actual_match_block}"
        f"PREVIOUS SUBTITLE:\n{request.previous_subtitle or '(yok)'}\n\n"
        f"CURRENT SUBTITLE:\n{request.current_subtitle}\n\n"
        f"NEXT SUBTITLE:\n{request.next_subtitle or '(yok)'}\n\n"
        f"{analyze_line}"
        "Explain:\n"
        "1. Its meaning in this exact context\n"
        "2. Its grammatical role\n"
        "3. Why this form or pattern is used here\n"
        "4. Whether it is an idiom, phrasal verb, grammar pattern, collocation, etc.\n"
        "5. A short and clear Turkish explanation\n"
        "6. One or two similar natural English examples with Turkish translations\n"
        "7. If there is a commonly confused similar structure, mention it briefly\n\n"
        "Do not give a general dictionary dump. Focus primarily on the provided "
        "subtitle context. Keep the explanation concise and useful for an "
        "intermediate English learner.\n\n"
        "Respond with ONLY a single JSON object, no prose outside it, with exactly "
        'these keys: "contextual_meaning" (string), "grammar_role" (string), '
        '"pattern_or_type" (string), "explanation_tr" (string), "confusion_note" '
        '(string, empty if not applicable), "examples" (a list of objects each with '
        '"english" and "turkish" string keys, 1-2 items).'
    )


def compute_cache_key(
    request: ContextAnalysisRequest,
    provider: str,
    model: str,
    prompt_version: str = CONTEXT_PROMPT_VERSION,
) -> str:
    raw = "\x1f".join([
        request.target,
        request.previous_subtitle,
        request.current_subtitle,
        request.next_subtitle,
        str(request.match_start),
        str(request.match_end),
        provider,
        model,
        prompt_version,
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def _result_from_dict(data: dict) -> AIAnalysisResult:
    fields = {key: str(data.get(key, "") or "") for key in _RESULT_KEYS}

    examples = []
    for item in data.get("examples", []) or []:
        if isinstance(item, dict):
            examples.append(AIExample(
                english=str(item.get("english", "") or ""),
                turkish=str(item.get("turkish", "") or ""),
            ))

    return AIAnalysisResult(examples=examples, **fields)


def _parse_result(raw_text: str) -> AIAnalysisResult:
    text = (raw_text or "").strip()
    if text.startswith("```"):
        text = text.strip("`")
        if text[:4].lower() == "json":
            text = text[4:]
        text = text.strip()

    try:
        data = json.loads(text)
    except json.JSONDecodeError as error:
        raise AIProviderError("Sağlayıcı yanıtı ayrıştırılamadı (geçerli JSON değil).") from error

    if not isinstance(data, dict):
        raise AIProviderError("Sağlayıcı yanıtı beklenen biçimde değil.")

    return _result_from_dict(data)


def result_from_cache(data: dict) -> AIAnalysisResult:
    """Rebuild an AIAnalysisResult from a Store.get_context_ai_analysis()
    dict (which also carries provider/model/generated_at — harmlessly
    ignored here since AIAnalysisResult doesn't include them)."""
    return _result_from_dict(data)


class OpenAIProvider:
    name = "openai"

    def __init__(self, api_key: str, model: str):
        self._api_key = api_key
        self._model = model

    def analyze_context(self, request: ContextAnalysisRequest) -> AIAnalysisResult:
        try:
            from openai import OpenAI
        except ImportError as error:
            raise AIProviderError(
                "openai paketi kurulu değil. requirements.txt dosyasını kurun."
            ) from error

        client = OpenAI(api_key=self._api_key)
        try:
            response = client.chat.completions.create(
                model=self._model,
                messages=[{"role": "user", "content": build_prompt(request)}],
                response_format={"type": "json_object"},
            )
        except Exception as error:
            raise AIProviderError(f"OpenAI isteği başarısız oldu: {error}") from error

        return _parse_result(response.choices[0].message.content)


class AnthropicProvider:
    name = "anthropic"

    def __init__(self, api_key: str, model: str):
        self._api_key = api_key
        self._model = model

    def analyze_context(self, request: ContextAnalysisRequest) -> AIAnalysisResult:
        try:
            import anthropic
        except ImportError as error:
            raise AIProviderError(
                "anthropic paketi kurulu değil. requirements.txt dosyasını kurun."
            ) from error

        client = anthropic.Anthropic(api_key=self._api_key)
        try:
            response = client.messages.create(
                model=self._model,
                max_tokens=1024,
                messages=[{"role": "user", "content": build_prompt(request)}],
            )
        except Exception as error:
            raise AIProviderError(f"Claude isteği başarısız oldu: {error}") from error

        text = "".join(
            block.text for block in response.content
            if getattr(block, "type", "") == "text"
        )
        return _parse_result(text)


class OllamaProvider:
    name = "ollama"

    def __init__(self, base_url: str, model: str):
        self._base_url = (base_url or "http://localhost:11434").rstrip("/")
        self._model = model

    def analyze_context(self, request: ContextAnalysisRequest) -> AIAnalysisResult:
        try:
            import httpx
        except ImportError as error:
            raise AIProviderError(
                "httpx paketi kurulu değil. requirements.txt dosyasını kurun."
            ) from error

        try:
            response = httpx.post(
                f"{self._base_url}/api/generate",
                json={
                    "model": self._model,
                    "prompt": build_prompt(request),
                    "stream": False,
                    "format": "json",
                },
                timeout=60,
            )
            response.raise_for_status()
        except Exception as error:
            raise AIProviderError(f"Ollama isteği başarısız oldu: {error}") from error

        payload = response.json()
        return _parse_result(payload.get("response", ""))


PROVIDER_CLASSES: dict[str, type] = {
    "openai": OpenAIProvider,
    "anthropic": AnthropicProvider,
    "ollama": OllamaProvider,
}

PROVIDER_LABELS: dict[str, str] = {
    "openai": "OpenAI",
    "anthropic": "Claude",
    "ollama": "Ollama / Yerel",
}


@dataclass(frozen=True)
class ProviderStatus:
    key: str
    label: str
    configured: bool
    model: str


class AIAnalysisService:
    """Builds the correct provider from environment configuration and the
    user's explicitly selected provider. Never falls back silently: if the
    selected provider isn't configured, the caller gets a clear error, not a
    request routed to a different provider.
    """

    def __init__(self, env: "os._Environ | dict | None" = None, provider_classes: dict | None = None):
        self._env = env if env is not None else os.environ
        self._provider_classes = provider_classes if provider_classes is not None else PROVIDER_CLASSES

    def _get(self, key: str, default: str = "") -> str:
        return self._env.get(key) or default

    def status_for(self, provider_key: str) -> ProviderStatus:
        if provider_key not in self._provider_classes:
            raise ValueError(f"Bilinmeyen sağlayıcı: {provider_key}")

        if provider_key == "openai":
            return ProviderStatus(
                "openai", PROVIDER_LABELS["openai"],
                configured=bool(self._get("OPENAI_API_KEY")),
                model=self._get("OPENAI_MODEL", DEFAULT_OPENAI_MODEL),
            )
        if provider_key == "anthropic":
            return ProviderStatus(
                "anthropic", PROVIDER_LABELS["anthropic"],
                configured=bool(self._get("ANTHROPIC_API_KEY")),
                model=self._get("ANTHROPIC_MODEL", DEFAULT_ANTHROPIC_MODEL),
            )
        if provider_key == "ollama":
            return ProviderStatus(
                "ollama", PROVIDER_LABELS["ollama"],
                configured=True,  # local, no API key required
                model=self._get("OLLAMA_MODEL", DEFAULT_OLLAMA_MODEL),
            )
        raise ValueError(f"Bilinmeyen sağlayıcı: {provider_key}")

    def all_statuses(self) -> list[ProviderStatus]:
        return [self.status_for(key) for key in self._provider_classes]

    def create_provider(self, provider_key: str) -> AIProvider:
        status = self.status_for(provider_key)

        if provider_key == "openai":
            if not status.configured:
                raise AIProviderError("OpenAI API anahtarı yapılandırılmamış.")
            return self._provider_classes["openai"](self._get("OPENAI_API_KEY"), status.model)

        if provider_key == "anthropic":
            if not status.configured:
                raise AIProviderError("Claude API anahtarı yapılandırılmamış.")
            return self._provider_classes["anthropic"](self._get("ANTHROPIC_API_KEY"), status.model)

        if provider_key == "ollama":
            base_url = self._get("OLLAMA_BASE_URL", "http://localhost:11434")
            return self._provider_classes["ollama"](base_url, status.model)

        raise ValueError(f"Bilinmeyen sağlayıcı: {provider_key}")

    def analyze(self, provider_key: str, request: ContextAnalysisRequest) -> AIAnalysisResult:
        provider = self.create_provider(provider_key)
        return provider.analyze_context(request)


class AIAnalysisWorker(QObject):
    """Runs one AIAnalysisService.analyze() call off the Qt main thread.
    One-shot: a fresh QThread/worker pair is created per request rather than
    a long-lived thread, since requests are infrequent and manual."""

    finished = Signal(object, object)  # (AIAnalysisResult | None, str | None)

    def __init__(self, service: AIAnalysisService, provider_key: str, request: ContextAnalysisRequest):
        super().__init__()
        self._service = service
        self._provider_key = provider_key
        self._request = request

    @Slot()
    def run(self):
        try:
            result = self._service.analyze(self._provider_key, self._request)
        except Exception as error:
            self.finished.emit(None, str(error))
            return
        self.finished.emit(result, None)
