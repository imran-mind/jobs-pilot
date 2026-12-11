"""Supervised background execution of LangGraph graphs with status the UI can poll.

`start_run` creates an `agent_runs` row (thread_id = run id), runs the compiled graph in an
asyncio task, and records status: running -> needs_input | succeeded | failed. `resume_run`
continues an interrupted graph with `Command(resume=value)` on the same thread.
"""

import asyncio
from typing import Any

import structlog
from bson import ObjectId
from langchain_core.runnables import RunnableConfig
from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph.state import CompiledStateGraph
from langgraph.types import Command

from app.agents.deps import Deps
from app.agents.registry import get_builder
from app.core.errors import AppError, NotFoundError
from app.db.repositories.agent_runs import AgentRunRepository
from app.models.agent_run import AgentRun

log = structlog.get_logger(__name__)

TERMINAL = {"succeeded", "failed"}


def _jsonable(value: Any) -> Any:
    if isinstance(value, ObjectId):
        return str(value)
    if isinstance(value, dict):
        return {str(k): _jsonable(v) for k, v in value.items()}
    if isinstance(value, list | tuple):
        return [_jsonable(v) for v in value]
    if hasattr(value, "model_dump"):
        return _jsonable(value.model_dump(mode="json"))
    return value


class AgentRunner:
    def __init__(self, deps: Deps, checkpointer: BaseCheckpointSaver[Any] | None) -> None:
        self.deps = deps
        self.checkpointer = checkpointer
        self.runs = AgentRunRepository(deps.db, deps.clock)
        self._graphs: dict[str, CompiledStateGraph[Any]] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}

    def graph(self, name: str) -> CompiledStateGraph[Any]:
        if name not in self._graphs:
            self._graphs[name] = get_builder(name)(self.deps, self.checkpointer)
        return self._graphs[name]

    def _config(self, run: AgentRun) -> RunnableConfig:
        return {
            "configurable": {"thread_id": run.thread_id},
            "metadata": {
                "user_id": str(run.user_id) if run.user_id else None,
                "run_id": run.id_str,
                "graph": run.graph,
            },
            "callbacks": self.deps.callbacks,
            "recursion_limit": 100,
        }

    async def start_run(
        self,
        graph_name: str,
        input: dict[str, Any],
        user_id: ObjectId | None,
        *,
        input_ref: dict[str, Any] | None = None,
        wait: bool = False,
    ) -> AgentRun:
        self.graph(graph_name)  # fail fast on unknown graphs
        run = await self.runs.create(
            AgentRun(user_id=user_id, graph=graph_name, input_ref=_jsonable(input_ref or {}))
        )
        await self._launch(run, input, wait=wait)
        return run

    async def resume_run(self, run_id: ObjectId, value: Any, *, wait: bool = False) -> AgentRun:
        run = await self.runs.get(run_id)
        if run is None:
            raise NotFoundError("run")
        if run.status != "needs_input":
            raise AppError("run_not_waiting", "This run is not waiting for input", 409)
        run = await self.runs.update(run.oid, status="running", needs_input=None) or run
        await self._launch(run, Command(resume=value), wait=wait)
        return run

    async def _launch(self, run: AgentRun, payload: Any, *, wait: bool) -> None:
        task = asyncio.create_task(self._execute(run, payload), name=f"run-{run.id_str}")
        self._tasks[run.id_str] = task
        task.add_done_callback(lambda _: self._tasks.pop(run.id_str, None))
        if wait:
            await task

    async def wait(self, run_id: str | ObjectId, max_wait: float = 60) -> AgentRun:
        """Wait for the current task of a run (tests, CLI, worker)."""
        task = self._tasks.get(str(run_id))
        if task is not None:
            await asyncio.wait_for(asyncio.shield(task), max_wait)
        run = await self.runs.get(ObjectId(str(run_id)))
        assert run is not None
        return run

    async def run_to_completion(
        self, graph_name: str, input: dict[str, Any], user_id: ObjectId | None, **kw: Any
    ) -> AgentRun:
        run = await self.start_run(graph_name, input, user_id, wait=True, **kw)
        return await self.wait(run.oid)

    async def _execute(self, run: AgentRun, payload: Any) -> None:
        graph = self.graph(run.graph)
        config = self._config(run)
        bound = log.bind(run_id=run.id_str, graph=run.graph)
        try:
            async for chunk in graph.astream(payload, config=config, stream_mode="updates"):
                for node in chunk:
                    if not node.startswith("__"):
                        await self.runs.update(run.oid, step=node)
            snapshot = await graph.aget_state(config)
            values: dict[str, Any] = dict(snapshot.values or {})
            if snapshot.next:
                interrupts = [i.value for t in snapshot.tasks for i in t.interrupts]
                await self.runs.update(
                    run.oid,
                    status="needs_input",
                    needs_input=_jsonable(interrupts[0] if interrupts else {}),
                    stats=_jsonable(values.get("stats", {})),
                )
                bound.info("agent_run.needs_input")
                return
            await self.runs.update(
                run.oid,
                status="succeeded",
                finished_at=self.deps.clock.now(),
                stats=_jsonable(values.get("stats", {})),
                output_ref=_jsonable(values.get("output_ref", {})),
            )
            bound.info("agent_run.succeeded")
        except asyncio.CancelledError:
            # Process shutdown (SIGTERM): record it so the run doesn't look stuck, then stop.
            bound.warning("agent_run.interrupted")
            await self.runs.update(
                run.oid,
                status="failed",
                error="interrupted by shutdown",
                finished_at=self.deps.clock.now(),
            )
            raise
        except Exception as exc:
            message = exc.message if isinstance(exc, AppError) else str(exc) or type(exc).__name__
            bound.error("agent_run.failed", error=message, exc_info=True)
            await self.runs.update(
                run.oid, status="failed", error=message[:500], finished_at=self.deps.clock.now()
            )

    async def shutdown(self) -> None:
        for task in list(self._tasks.values()):
            task.cancel()
        await asyncio.gather(*self._tasks.values(), return_exceptions=True)
