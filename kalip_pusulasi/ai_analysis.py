"""AI context-analysis boundary.

This module defines the interface a future AI provider must implement, plus a
fully offline stub (`NullAiAnalyzer`) used until a real provider is chosen.
No implementation in this file performs, or may perform, a network call.

`AiAnalyzer.analyze` must only ever be invoked in direct response to an
explicit user action (a button click). Nothing in the subtitle tracking,
matching, or occurrence-recording pipeline may call it automatically.
"""
from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timezone
from typing import Protocol

from .core import Word


@dataclass
class AiAnalysisResult:
    occurrence_id: int
    provider: str
    meaning_in_context: str
    grammar_note: str = ""
    idiom_note: str = ""
    similar_examples: list[str] = field(default_factory=list)
    generated_at: str = ""

    def __post_init__(self) -> None:
        if not self.generated_at:
            self.generated_at = datetime.now(timezone.utc).isoformat()


class AiAnalyzer(Protocol):
    """Implemented by any future provider (local model, remote API, ...)."""

    def analyze(self, occurrence: dict, word: Word) -> AiAnalysisResult: ...


class NullAiAnalyzer:
    """Offline stand-in. Never touches the network or any external service.

    This is the only analyzer wired into the app today. Swapping in a real
    provider later means constructing a different `AiAnalyzer` implementation
    in app.py — no changes required in ContextWindow or Store.
    """

    provider_name = "none"

    def analyze(self, occurrence: dict, word: Word) -> AiAnalysisResult:
        return AiAnalysisResult(
            occurrence_id=occurrence["id"],
            provider=self.provider_name,
            meaning_in_context=(
                "Bu özellik için henüz bir AI sağlayıcı yapılandırılmadı. "
                "Bu, gerçek bir analiz değildir."
            ),
        )
