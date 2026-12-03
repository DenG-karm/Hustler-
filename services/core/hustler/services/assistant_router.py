"""
Hustler AI Akıllı Model Yönlendirici (Auto / Fast / Deep / Groq / Local).
Sorgu karmasikligina ve secilen moda gore Gemini 2.5 Pro, Gemini 2.5 Flash,
Groq Llama 3.3 70B veya yerel SQLite analizoru arasinda kesintisiz yonlendirme yapar.
"""

from __future__ import annotations

from collections.abc import Callable
import os
from typing import Literal, Protocol

import structlog

from services.core.hustler.infrastructure.llm_port import LLMPort, LLMResponse

logger = structlog.get_logger()

ModelMode = Literal["auto", "fast", "deep", "groq", "local"]
AVAILABLE_MODES: tuple[ModelMode, ...] = ("auto", "fast", "deep", "groq", "local")

GEMINI_FAST_MODEL = "gemini-2.5-flash"
GEMINI_DEEP_MODEL = "gemini-2.5-pro"
GROQ_MODEL = "llama-3.3-70b-versatile"

_DEEP_KEYWORDS: tuple[str, ...] = (
    "strateji", "analiz", "senaryo", "kanca", "kurgu", "karşılaştır", "neden", "plan", "formül",
)

class ChatLlmProto(Protocol):
    api_key: str
    async def generate_text(self, prompt: str) -> LLMResponse: ...


def select_auto_target(message: str, detail_level: str) -> Literal["fast", "deep"]:
    """Auto modunda mesaj uzunlugu, detay tercihi veya derin analiz kelimelerine gore hedef secer."""
    if detail_level == "detailed" or len(message.strip()) >= 140:
        return "deep"
    low = message.lower()
    if any(kw in low for kw in _DEEP_KEYWORDS):
        return "deep"
    return "fast"


def _build_fallback_chain(
    model_mode: ModelMode, message: str, detail_level: str
) -> list[str]:
    if model_mode == "local":
        return ["local"]
    if model_mode == "groq":
        return ["groq", "fast", "local"]
    if model_mode == "deep":
        return ["deep", "fast", "groq", "local"]
    if model_mode == "fast":
        return ["fast", "groq", "local"]
    target = select_auto_target(message, detail_level)
    return ["deep", "fast", "groq", "local"] if target == "deep" else ["fast", "groq", "local"]


async def _run_with_port(
    prompt: str, model_id: str, gemini_key: str, llm: ChatLlmProto | None
) -> LLMResponse:
    if isinstance(llm, LLMPort):
        return await llm.generate_text(prompt, model_override=model_id)
    port = LLMPort(api_key=gemini_key, max_tokens=500_000)
    try:
        return await port.generate_text(prompt, model_override=model_id)
    finally:
        await port.close()

async def _call_llm_step(
    step: str, prompt: str, gemini_key: str, groq_key: str, llm: ChatLlmProto | None
) -> tuple[str, str] | None:
    if step in ("deep", "fast"):
        model_id = GEMINI_DEEP_MODEL if step == "deep" else GEMINI_FAST_MODEL
        if llm is not None and not isinstance(llm, LLMPort):
            if getattr(llm, "api_key", "") or gemini_key:
                res = await llm.generate_text(prompt)
                return (res.text, model_id)
            return None
        if not gemini_key:
            return None
        res = await _run_with_port(prompt, model_id, gemini_key, llm)
        return (res.text, model_id)

    if step == "groq":
        if not groq_key:
            return None
        if not os.environ.get("GROQ_API_KEY"):
            os.environ["GROQ_API_KEY"] = groq_key
        res = await _run_with_port(prompt, GROQ_MODEL, gemini_key, llm)
        return (res.text, GROQ_MODEL)

    return None


async def execute_routed_chat(
    prompt: str,
    model_mode: ModelMode,
    detail_level: str,
    message: str,
    gemini_key: str,
    groq_key: str,
    local_reply_fn: Callable[[], str],
    llm: ChatLlmProto | None = None,
) -> tuple[str, str, str]:
    """Secili moda ve fallback zincirine gore (reply_text, provider, routed_mode) dondurur."""
    chain = _build_fallback_chain(model_mode, message, detail_level)
    for step in chain:
        if step == "local":
            return (local_reply_fn(), "hustler-local-analyzer", "local")
        try:
            out = await _call_llm_step(step, prompt, gemini_key, groq_key, llm)
            if out and out[0].strip():
                return (out[0], out[1], step)
        except Exception as exc:
            logger.warning("assistant_router_fallback", step=step, error=str(exc))
    return (local_reply_fn(), "hustler-local-analyzer", "local")
