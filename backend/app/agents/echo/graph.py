"""Tiny demo graph used only in tests to prove run status, failure and interrupt/resume."""

import asyncio
from typing import Any, TypedDict

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import interrupt

from app.agents.deps import Deps


class EchoState(TypedDict, total=False):
    text: str
    ask: bool
    fail: bool
    sleep: float
    answer: str
    stats: dict[str, Any]


def build_graph(
    deps: Deps, checkpointer: BaseCheckpointSaver[Any] | None = None
) -> CompiledStateGraph[Any]:
    async def shout(state: EchoState) -> EchoState:
        if state.get("sleep"):
            await asyncio.sleep(state["sleep"])
        if state.get("fail"):
            raise RuntimeError("echo failed on purpose")
        return {"text": state.get("text", "").upper()}

    async def ask(state: EchoState) -> EchoState:
        answer = interrupt({"question": f"confirm {state.get('text')}?"})
        return {"answer": str(answer)}

    async def done(state: EchoState) -> EchoState:
        return {"stats": {"length": len(state.get("text", ""))}}

    def route(state: EchoState) -> str:
        return "ask" if state.get("ask") else "done"

    g = StateGraph(EchoState)
    g.add_node("shout", shout)
    g.add_node("ask", ask)
    g.add_node("done", done)
    g.add_edge(START, "shout")
    g.add_conditional_edges("shout", route, {"ask": "ask", "done": "done"})
    g.add_edge("ask", "done")
    g.add_edge("done", END)
    return g.compile(checkpointer=checkpointer)
