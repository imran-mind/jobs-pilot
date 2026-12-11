"""`python -m app.cli boards ...`: manage the ATS board registry (`company_boards`)."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, cast

import typer
import yaml

from app.config import get_settings
from app.core.clock import SystemClock
from app.db.client import Db, create_client, database
from app.db.indexes import apply_indexes
from app.db.repositories.company_boards import CompanyBoardRepository
from app.models.job import BoardProvider
from app.sources.base import SourceError, SourceHttp, make_http_client

boards_cli = typer.Typer(no_args_is_help=True, help="Company ATS boards to poll")
SEED_PATH = Path(__file__).resolve().parent.parent / "sources" / "seed_boards.yaml"
PROVIDERS = ("greenhouse", "lever", "ashby")
CHECK_URLS = {
    "greenhouse": "https://boards-api.greenhouse.io/v1/boards/{token}/jobs",
    "lever": "https://api.lever.co/v0/postings/{token}?mode=json&limit=1",
    "ashby": "https://api.ashbyhq.com/posting-api/job-board/{token}",
}


def _with_repo(fn: Callable[[CompanyBoardRepository], Awaitable[None]]) -> None:
    async def run() -> None:
        settings = get_settings()
        client = create_client(settings)
        db: Db = database(client, settings.mongodb_db)
        await apply_indexes(db)
        try:
            await fn(CompanyBoardRepository(db, SystemClock()))
        finally:
            await client.close()

    asyncio.run(run())


def _provider(value: str) -> BoardProvider:
    if value not in PROVIDERS:
        raise typer.BadParameter(f"provider must be one of {', '.join(PROVIDERS)}")
    return cast(BoardProvider, value)


def load_seed(path: Path = SEED_PATH) -> list[dict[str, Any]]:
    data = yaml.safe_load(path.read_text())
    return list(data["boards"])


@boards_cli.command("add")
def add(
    provider: str,
    token: str,
    company: str = typer.Option(..., help="Display name"),
    region: list[str] = typer.Option([], help="Region hint, e.g. IN, US, EU, remote"),
) -> None:
    async def go(repo: CompanyBoardRepository) -> None:
        board, created = await repo.add(_provider(provider), token, company, region)
        typer.echo(f"{'added' if created else 're-enabled'} {board.provider}:{board.board_token}")

    _with_repo(go)


@boards_cli.command("disable")
def disable(provider: str, token: str) -> None:
    async def go(repo: CompanyBoardRepository) -> None:
        ok = await repo.set_enabled(_provider(provider), token, False)
        typer.echo("disabled" if ok else "not found")

    _with_repo(go)


@boards_cli.command("list")
def list_boards() -> None:
    async def go(repo: CompanyBoardRepository) -> None:
        for b in await repo.list():
            state = "on " if b.enabled else "off"
            err = f"  error: {b.last_error}" if b.last_error else ""
            typer.echo(f"[{state}] {b.provider:10} {b.board_token:28} {b.company}{err}")

    _with_repo(go)


@boards_cli.command("import")
def import_seed(path: Path = typer.Option(SEED_PATH, help="YAML with a `boards` list")) -> None:
    """Add every board from the seed list (idempotent)."""

    async def go(repo: CompanyBoardRepository) -> None:
        added = 0
        for b in load_seed(path):
            _, created = await repo.add(
                _provider(b["provider"]), b["token"], b["company"], b.get("regions", [])
            )
            added += int(created)
        typer.echo(f"imported {added} new boards")

    _with_repo(go)


@boards_cli.command("check")
def check() -> None:
    """Call each enabled board once and record `last_error` for broken ones."""

    async def go(repo: CompanyBoardRepository) -> None:
        async with make_http_client() as client:
            http = SourceHttp(client, per_second=4.0, max_retries=1)
            broken = 0
            for b in await repo.list(enabled_only=True):
                try:
                    await http.get_json(CHECK_URLS[b.provider].format(token=b.board_token))
                    await repo.record_poll(b.oid, None)
                except SourceError as exc:
                    broken += 1
                    await repo.record_poll(b.oid, str(exc))
                    typer.echo(f"broken {b.provider}:{b.board_token}: {exc}")
            typer.echo(f"checked, {broken} broken")

    _with_repo(go)
