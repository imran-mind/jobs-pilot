"""Preferences (hard filters + digest settings)."""

from bson import ObjectId

from app.db.repositories.preferences import PreferencesRepository
from app.db.repositories.profiles import ProfileRepository
from app.models.preferences import PreferencesContent
from app.services.locations import normalize_location


async def defaults_for(user_id: ObjectId, profiles: ProfileRepository) -> PreferencesContent:
    prefs = PreferencesContent()
    profile = await profiles.get_current(user_id)
    if profile:
        titles = [profile.headline] if profile.headline else []
        if profile.experiences:
            titles.append(profile.experiences[0].title)
        prefs.target_titles = list(dict.fromkeys(t for t in titles if t))[:3]
        if profile.contact.location:
            loc = normalize_location(profile.contact.location)
            prefs.locations = [loc]
    return prefs


class PreferencesService:
    def __init__(self, repo: PreferencesRepository, profiles: ProfileRepository) -> None:
        self.repo = repo
        self.profiles = profiles

    async def get(self, user_id: ObjectId) -> tuple[PreferencesContent, bool]:
        saved = await self.repo.get(user_id)
        if saved:
            return PreferencesContent.model_validate(
                saved.model_dump(include=set(PreferencesContent.model_fields))
            ), True
        return await defaults_for(user_id, self.profiles), False

    async def put(self, user_id: ObjectId, body: PreferencesContent) -> PreferencesContent:
        body.target_titles = list(dict.fromkeys(t.strip() for t in body.target_titles if t.strip()))
        body.locations = [normalize_location(loc) for loc in body.locations]
        body.excluded_companies = list(
            dict.fromkeys(c.strip() for c in body.excluded_companies if c.strip())
        )
        body.excluded_industries = list(
            dict.fromkeys(i.strip() for i in body.excluded_industries if i.strip())
        )
        saved = await self.repo.upsert(user_id, body)
        return PreferencesContent.model_validate(
            saved.model_dump(include=set(PreferencesContent.model_fields))
        )
