"""Dependencies injected into every graph (`build_graph(deps)`), so nodes stay testable."""

from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler
from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

from app.config import Settings
from app.core.clock import Clock
from app.db.client import Db
from app.email.base import EmailSender
from app.llm.models import Role, get_chat_model, get_embeddings


@dataclass
class Deps:
    db: Db
    settings: Settings
    clock: Clock
    email: EmailSender
    chat: Callable[[Role], BaseChatModel] = field(default=None)  # type: ignore[assignment]
    embeddings: Embeddings = field(default=None)  # type: ignore[assignment]
    callbacks: list[BaseCallbackHandler] = field(default_factory=list)
    extra: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if self.chat is None:
            settings = self.settings
            self.chat = lambda role: get_chat_model(role, settings)
        if self.embeddings is None:
            self.embeddings = get_embeddings(self.settings)

    def llm_metadata(self, config: dict[str, Any] | None, node: str) -> dict[str, Any]:
        """Metadata for llm_usage, taken from the graph's RunnableConfig."""
        meta = dict((config or {}).get("metadata") or {})
        return {
            "user_id": meta.get("user_id"),
            "run_id": meta.get("run_id"),
            "graph": meta.get("graph"),
            "node": node,
        }
