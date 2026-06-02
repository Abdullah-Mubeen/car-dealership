import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.middleware.auth import CurrentUser, get_current_user, require_role
from app.utils.supabase_client import get_svc

router = APIRouter(tags=["Organization"])
logger = logging.getLogger(__name__)


class OrgSettings(BaseModel):
    system_prompt: str | None = None
    llm_model: str | None = None
    language: str | None = None


@router.get("/org/settings", response_model=OrgSettings, summary="Get your org's AI settings")
async def get_org_settings(
    user: CurrentUser = Depends(get_current_user),
) -> OrgSettings:
    svc = get_svc()
    result = await asyncio.to_thread(
        lambda: svc.table("organizations")
        .select("settings")
        .eq("id", user.org_id)
        .maybe_single()
        .execute()
    )
    if not result.data:
        raise HTTPException(404, "Organization not found.")
    settings = result.data.get("settings") or {}
    return OrgSettings(
        system_prompt=settings.get("system_prompt"),
        llm_model=settings.get("llm_model"),
        language=settings.get("language"),
    )


@router.patch("/org/settings", response_model=OrgSettings, summary="Update your org's AI settings")
async def update_org_settings(
    body: OrgSettings,
    user: CurrentUser = require_role("admin"),
) -> OrgSettings:
    svc = get_svc()

    # Fetch current settings first so we only overwrite provided fields
    current = await asyncio.to_thread(
        lambda: svc.table("organizations")
        .select("settings")
        .eq("id", user.org_id)
        .maybe_single()
        .execute()
    )
    if not current.data:
        raise HTTPException(404, "Organization not found.")

    merged = dict(current.data.get("settings") or {})
    patch = body.model_dump(exclude_none=True)
    merged.update(patch)

    await asyncio.to_thread(
        lambda: svc.table("organizations")
        .update({"settings": merged})
        .eq("id", user.org_id)
        .execute()
    )
    logger.info("Org settings updated | org=%s | fields=%s", user.org_id, list(patch.keys()))
    return OrgSettings(**merged)
