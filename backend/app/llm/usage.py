"""Callback handler that records every chat-model call in `llm_usage` (CLAUDE.md rule 11)."""

import time
from typing import Any
from uuid import UUID

import structlog
from bson import ObjectId
from langchain_core.callbacks import AsyncCallbackHandler
from langchain_core.messages import BaseMessage
from langchain_core.outputs import LLMResult

from app.config import Settings
from app.db.repositories.llm_usage import LlmUsageRepository
from app.models.llm_usage import LlmUsage

log = structlog.get_logger(__name__)


def cost_usd(settings: Settings, model: str, inp: int, out: int, cache_read: int = 0) -> float:
    prices = settings.llm_prices.get(model)
    if prices is None:
        prices = next(
            (p for name, p in settings.llm_prices.items() if model.startswith(name)), None
        )
    if prices is None:
        return 0.0
    return round(
        (
            inp * prices.get("input", 0)
            + out * prices.get("output", 0)
            + cache_read * prices.get("cache_read", 0)
        )
        / 1_000_000,
        6,
    )


def _oid(value: Any) -> ObjectId | None:
    if isinstance(value, ObjectId):
        return value
    if isinstance(value, str) and ObjectId.is_valid(value):
        return ObjectId(value)
    return None


class UsageCallbackHandler(AsyncCallbackHandler):
    """Pass in `config={"callbacks": [handler], "metadata": {...}}` on every graph invocation."""

    def __init__(self, repo: LlmUsageRepository, settings: Settings) -> None:
        self.repo = repo
        self.settings = settings
        self._starts: dict[UUID, tuple[float, dict[str, Any], str]] = {}

    async def on_chat_model_start(
        self,
        serialized: dict[str, Any],
        messages: list[list[BaseMessage]],
        *,
        run_id: UUID,
        metadata: dict[str, Any] | None = None,
        **kwargs: Any,
    ) -> None:
        invocation = kwargs.get("invocation_params") or {}
        model = str(invocation.get("model") or invocation.get("model_name") or "")
        self._starts[run_id] = (time.perf_counter(), dict(metadata or {}), model)

    async def on_llm_end(self, response: LLMResult, *, run_id: UUID, **kwargs: Any) -> None:
        started, metadata, model = self._starts.pop(run_id, (time.perf_counter(), {}, ""))
        inp = out = cache = 0
        for gens in response.generations:
            for gen in gens:
                msg = getattr(gen, "message", None)
                usage = getattr(msg, "usage_metadata", None) or {}
                inp += int(usage.get("input_tokens", 0))
                out += int(usage.get("output_tokens", 0))
                details = usage.get("input_token_details") or {}
                cache += int(details.get("cache_read", 0) or 0)
                meta = getattr(msg, "response_metadata", None) or {}
                model = str(meta.get("model_name") or meta.get("model") or model)
        model = model or "unknown"
        doc = LlmUsage(
            user_id=_oid(metadata.get("user_id")),
            run_id=_oid(metadata.get("run_id")),
            graph=metadata.get("graph"),
            node=metadata.get("node") or metadata.get("langgraph_node"),
            prompt_id=metadata.get("prompt_id"),
            model=model,
            input_tokens=inp,
            output_tokens=out,
            cache_read_tokens=cache,
            cost_usd=cost_usd(self.settings, model, inp, out, cache),
            latency_ms=int((time.perf_counter() - started) * 1000),
        )
        try:
            await self.repo.record(doc)
        except Exception as exc:  # never fail a run because accounting failed
            log.error("llm_usage.record_failed", error=str(exc))
