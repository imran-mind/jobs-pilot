"""Command line entry point: `uv run python -m app.cli --help`."""

import asyncio
import json
import sys

import typer

from app.config import get_settings

cli = typer.Typer(no_args_is_help=True, help="JobPilot backend CLI")


def _register_subcommands() -> None:
    from app.cli.boards import boards_cli

    cli.add_typer(boards_cli, name="boards")


_register_subcommands()


@cli.command("db-init")
def db_init() -> None:
    """Apply indexes and create Atlas vector search indexes."""
    from app.db.client import create_client, database
    from app.db.indexes import apply_indexes, apply_vector_indexes

    async def run() -> None:
        settings = get_settings()
        client = create_client(settings)
        db = database(client, settings.mongodb_db)
        await apply_indexes(db)
        await apply_vector_indexes(db, settings)
        await client.close()
        typer.echo("indexes ready")

    asyncio.run(run())


@cli.command("openapi")
def openapi() -> None:
    """Print the OpenAPI schema (no server, no database)."""
    from app.config import Settings
    from app.main import create_app

    app = create_app(Settings(env="development"), connect_db=False)
    sys.stdout.write(json.dumps(app.openapi(), indent=2, sort_keys=True) + "\n")


@cli.command("seed")
def seed(target: str = typer.Argument("dev", help="dev | e2e")) -> None:
    """Seed the database with the fictional persona. `e2e` drops the database first."""
    from app.cli.seed.runner import run_seed

    asyncio.run(run_seed(get_settings(), target))
    typer.echo(f"seeded {target}")


@cli.command("run-ingest")
def run_ingest_cmd(
    source: list[str] = typer.Option([], "--source", help="Only these sources, e.g. fixtures"),
) -> None:
    """Run one job ingestion now (fetch, dedupe, quality, analysis, embeddings)."""
    from app.agents.deps import Deps
    from app.core.clock import SystemClock
    from app.db.client import create_client, database
    from app.db.indexes import apply_indexes
    from app.email.base import get_email_sender
    from app.worker.jobs.ingest import ingest_once

    async def go() -> None:
        settings = get_settings()
        client = create_client(settings)
        db = database(client, settings.mongodb_db)
        await apply_indexes(db)
        deps = Deps(db=db, settings=settings, clock=SystemClock(), email=get_email_sender(settings))
        try:
            run = await ingest_once(deps, only=source or None)
        finally:
            await client.close()
        if run is None:
            typer.echo("another ingestion is running; skipped")
            return
        stats = {k: v for k, v in run.stats.items() if k != "sources"}
        typer.echo(json.dumps({"status": run.status, "error": run.error, **stats}, default=str))
        if run.status != "succeeded":
            raise typer.Exit(1)

    asyncio.run(go())


def main() -> None:
    cli()


if __name__ == "__main__":
    main()
