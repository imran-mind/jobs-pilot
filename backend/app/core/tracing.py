"""Optional LangSmith tracing (S63). Off unless LANGSMITH_TRACING=true and a key is set.

We never let LangChain's env-driven auto tracer run: it would send raw metadata.
Instead an explicit tracer is added to the graph callbacks, and its client replaces
`user_id` in every run's metadata with a keyed hash before anything leaves the process.
"""

import hashlib
import hmac
import os
from typing import Any

from langchain_core.callbacks import BaseCallbackHandler

from app.config import Settings

ENV_TRACING_FLAGS = ("LANGSMITH_TRACING", "LANGCHAIN_TRACING_V2", "LANGCHAIN_TRACING")


def hash_user_id(user_id: str, secret: str) -> str:
    return hmac.new(secret.encode(), user_id.encode(), hashlib.sha256).hexdigest()[:16]


def scrub_metadata(metadata: dict[str, Any], secret: str) -> dict[str, Any]:
    out = dict(metadata)
    user_id = out.pop("user_id", None)
    if user_id:
        out["user_hash"] = hash_user_id(str(user_id), secret)
    return out


def tracing_enabled(settings: Settings) -> bool:
    return bool(settings.langsmith_tracing and settings.langsmith_api_key)


def disable_env_tracing() -> None:
    """Turn off LangChain's implicit tracer, whatever the environment says."""
    for flag in ENV_TRACING_FLAGS:
        os.environ[flag] = "false"


def observability_callbacks(settings: Settings) -> list[BaseCallbackHandler]:
    """Callbacks to add to every graph run: a scrubbed LangSmith tracer, or nothing."""
    disable_env_tracing()
    if not tracing_enabled(settings):
        return []
    from langchain_core.tracers.langchain import LangChainTracer
    from langsmith import Client

    assert settings.langsmith_api_key is not None
    secret = settings.signing_secret.get_secret_value()
    client = Client(
        api_key=settings.langsmith_api_key.get_secret_value(),
        hide_metadata=lambda meta: scrub_metadata(meta, secret),
    )
    return [LangChainTracer(project_name=settings.langsmith_project, client=client)]
