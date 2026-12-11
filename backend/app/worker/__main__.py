"""Worker process: `uv run python -m app.worker`."""

import asyncio

from app.worker.main import run

asyncio.run(run())
