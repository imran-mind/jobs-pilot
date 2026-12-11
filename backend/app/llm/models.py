"""The only place that constructs chat and embedding models.

CLAUDE.md: never call a provider SDK directly; use get_chat_model and get_embeddings.
"""

from typing import Literal

from langchain_core.embeddings import Embeddings
from langchain_core.language_models import BaseChatModel

from app.config import Settings, get_settings
from app.llm.fakes import FakeChatModel, FakeEmbeddings

Role = Literal["extraction", "reasoning", "rewrite"]


def model_id_for(role: Role, settings: Settings) -> str:
    return settings.llm_model_extraction if role == "extraction" else settings.llm_model_reasoning


def get_chat_model(role: Role, settings: Settings | None = None) -> BaseChatModel:
    settings = settings or get_settings()
    if settings.fake_llm:
        return FakeChatModel(fixtures_dir=settings.llm_fixtures_dir)
    from langchain_anthropic import ChatAnthropic

    temperature = {
        "extraction": settings.llm_temperature_extraction,
        "reasoning": settings.llm_temperature_reasoning,
        "rewrite": settings.llm_temperature_rewrite,
    }[role]
    if settings.anthropic_api_key is None:
        raise RuntimeError("ANTHROPIC_API_KEY is not set (or use FAKE_LLM=1)")
    return ChatAnthropic(
        model=model_id_for(role, settings),
        temperature=temperature,
        max_tokens=settings.llm_max_tokens,
        api_key=settings.anthropic_api_key,
        max_retries=3,
    )


def get_embeddings(settings: Settings | None = None) -> Embeddings:
    settings = settings or get_settings()
    if settings.fake_llm:
        return FakeEmbeddings(settings.embedding_dimensions)
    from langchain_voyageai import VoyageAIEmbeddings

    if settings.voyage_api_key is None:
        raise RuntimeError("VOYAGE_API_KEY is not set (or use FAKE_LLM=1)")
    return VoyageAIEmbeddings(
        model=settings.embedding_model,
        voyage_api_key=settings.voyage_api_key,
        output_dimension=settings.embedding_dimensions,
        batch_size=64,
    )
