"""One helper for every structured LLM call: prompt → schema, metadata for usage, one retry."""

from typing import Any

import structlog
from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.language_models import BaseChatModel
from langchain_core.messages import BaseMessage, HumanMessage, SystemMessage
from pydantic import BaseModel, ValidationError

from app.core.errors import AppError
from app.llm.prompts import RenderedPrompt

log = structlog.get_logger(__name__)


class LlmOutputError(AppError):
    def __init__(self, prompt_id: str) -> None:
        super().__init__(
            "llm_output_invalid", f"The model returned invalid output for {prompt_id}", 502
        )


def to_messages(prompt: RenderedPrompt) -> list[BaseMessage]:
    messages: list[BaseMessage] = []
    if prompt.system:
        messages.append(SystemMessage(prompt.system))
    messages.append(HumanMessage(prompt.user or "Follow the instructions above."))
    return messages


async def call_structured[S: BaseModel](
    model: BaseChatModel,
    schema: type[S],
    prompt: RenderedPrompt,
    *,
    metadata: dict[str, Any] | None = None,
    callbacks: list[BaseCallbackHandler] | None = None,
) -> S:
    """Invoke `model` for `schema`. Retries once on invalid output, then raises LlmOutputError."""
    runnable = model.with_structured_output(schema)
    config: dict[str, Any] = {
        "metadata": {
            **(metadata or {}),
            "prompt_id": prompt.prompt_id,
            "prompt_version": prompt.version,
        },
    }
    if callbacks:
        config["callbacks"] = callbacks
    messages = to_messages(prompt)
    for attempt in (1, 2):
        try:
            result = await runnable.ainvoke(messages, config=config)  # type: ignore[arg-type]
            return result if isinstance(result, schema) else schema.model_validate(result)
        except (ValidationError, ValueError) as exc:
            log.warning(
                "llm.invalid_output",
                prompt_id=prompt.prompt_id,
                attempt=attempt,
                error=str(exc)[:200],
            )
    raise LlmOutputError(prompt.prompt_id)
