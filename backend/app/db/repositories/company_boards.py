"""ATS boards to poll (`company_boards`). Shared, not user-owned."""

from bson import ObjectId
from pymongo.errors import DuplicateKeyError

from app.db.repositories.base import BaseRepository
from app.models.job import BoardProvider, CompanyBoard


class CompanyBoardRepository(BaseRepository[CompanyBoard]):
    collection_name = "company_boards"
    model = CompanyBoard

    async def add(
        self, provider: BoardProvider, token: str, company: str, regions: list[str] | None = None
    ) -> tuple[CompanyBoard, bool]:
        """Returns (board, created). Re-adding an existing board re-enables it."""
        try:
            board = await self._insert(
                CompanyBoard(
                    provider=provider, board_token=token, company=company, regions=regions or []
                )
            )
            return board, True
        except DuplicateKeyError:
            board_or_none = await self._update_one(
                {"provider": provider, "board_token": token}, {"enabled": True}
            )
            assert board_or_none is not None
            return board_or_none, False

    async def get(self, provider: str, token: str) -> CompanyBoard | None:
        return await self._find_one({"provider": provider, "board_token": token})

    async def list(self, *, enabled_only: bool = False) -> list[CompanyBoard]:
        query = {"enabled": True} if enabled_only else {}
        docs = await self.coll.find(query).sort([("provider", 1), ("board_token", 1)]).to_list()
        return [CompanyBoard.model_validate(d) for d in docs]

    async def set_enabled(self, provider: str, token: str, enabled: bool) -> bool:
        res = await self.coll.update_one(
            {"provider": provider, "board_token": token}, {"$set": {"enabled": enabled}}
        )
        return res.matched_count == 1

    async def record_poll(self, board_id: ObjectId, error: str | None) -> None:
        fields: dict[str, object] = {"last_error": error}
        if error is None:
            fields["last_polled_at"] = self.clock.now()
        await self._update_one({"_id": board_id}, fields)
