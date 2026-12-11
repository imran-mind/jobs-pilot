import pytest
from bson import ObjectId
from pydantic import BaseModel

from app.config import Settings
from app.db.client import Db
from app.db.repositories.llm_usage import LlmUsageRepository
from app.llm.models import get_chat_model
from app.llm.prompts import load_prompt
from app.llm.structured import call_structured
from app.llm.usage import UsageCallbackHandler, cost_usd

pytestmark = pytest.mark.integration


class Out(BaseModel):
    text: str


async def test_usage_callback_writes_one_doc_per_call_with_metadata(
    db: Db, test_settings: Settings
) -> None:
    repo = LlmUsageRepository(db)
    handler = UsageCallbackHandler(repo, test_settings)
    user_id, run_id = ObjectId(), ObjectId()
    prompt = load_prompt("_test/echo").render(who="x", what="y")
    model = get_chat_model("extraction", test_settings)
    meta = {"user_id": str(user_id), "run_id": str(run_id), "graph": "test", "node": "echo"}
    await call_structured(model, Out, prompt, metadata=meta, callbacks=[handler])
    await call_structured(model, Out, prompt, metadata=meta, callbacks=[handler])

    docs = await repo.list_for_user(user_id)
    assert len(docs) == 2
    d = docs[0]
    assert d.run_id == run_id and d.graph == "test" and d.node == "echo"
    assert d.prompt_id == "_test.echo" and d.model == "fake"
    assert d.input_tokens > 0 and d.output_tokens > 0


def test_cost_uses_price_table(test_settings: Settings) -> None:
    assert cost_usd(test_settings, "claude-sonnet-5-5", 1_000_000, 1_000_000) == 18.0
    assert cost_usd(test_settings, "unknown-model", 10, 10) == 0.0
