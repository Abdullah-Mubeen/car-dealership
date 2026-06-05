"""Admin endpoints to connect a dealership's Autoflex account and check status.

Credentials are validated with a real login first, then stored encrypted in
Supabase Vault — only the vault ids live on the organizations row. This mirrors the
WhatsApp/WaSender connect flow so the security model stays consistent.
"""
import asyncio
import logging

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.config import get_settings
from app.middleware.auth import CurrentUser, get_current_user, require_role
from app.services.autoflex import AutoflexClient, AutoflexError
from app.utils.supabase_client import get_svc, vault_write

router = APIRouter(tags=["Autoflex"])
logger = logging.getLogger(__name__)


class AutoflexConnect(BaseModel):
    api_key: str
    username: str
    password: str
    api_url: str | None = None  # bootstrap entrypoint; defaults to server config


class AutoflexStatus(BaseModel):
    enabled: bool
    api_url: str | None = None
    last_sync_at: str | None = None


@router.post("/autoflex/connect", summary="Connect this dealership's Autoflex account")
async def connect(body: AutoflexConnect, user: CurrentUser = require_role("admin")) -> dict:
    bootstrap = (body.api_url or get_settings().autoflex_api_url or "").strip()
    if not bootstrap:
        raise HTTPException(503, "Autoflex entrypoint URL is not configured on the server.")

    # 1. Validate the credentials with a real login (also resolves the authoritative
    #    api_url). Nothing is stored unless this succeeds.
    client = AutoflexClient(
        api_key=body.api_key,
        username=body.username,
        password=body.password,
        base_url=bootstrap,
    )
    try:
        info = await client.authenticate()
    except AutoflexError as exc:
        raise HTTPException(400, f"Autoflex login failed: {exc}") from exc
    except Exception as exc:
        raise HTTPException(502, f"Could not reach Autoflex: {exc}") from exc

    # 2. Store secrets in Vault (idempotent on name), keep only the ids on the org row.
    org_id = user.org_id
    api_key_id = await vault_write(f"autoflex_apikey_{org_id}", body.api_key)
    username_id = await vault_write(f"autoflex_user_{org_id}", body.username)
    password_id = await vault_write(f"autoflex_pass_{org_id}", body.password)

    svc = get_svc()
    await asyncio.to_thread(
        lambda: svc.table("organizations")
        .update({
            "autoflex_api_key_id": api_key_id,
            "autoflex_username_id": username_id,
            "autoflex_password_id": password_id,
            "autoflex_api_url": info["api_url"],
            "autoflex_enabled": True,
        })
        .eq("id", org_id)
        .execute()
    )
    logger.info("Autoflex connected | org=%s | api_url=%s", org_id, info["api_url"])
    return {"connected": True, "api_url": info["api_url"]}


@router.get("/autoflex/status", response_model=AutoflexStatus, summary="Autoflex connection status")
async def status(user: CurrentUser = Depends(get_current_user)) -> AutoflexStatus:
    svc = get_svc()
    org = await asyncio.to_thread(
        lambda: svc.table("organizations")
        .select("autoflex_enabled, autoflex_api_url, autoflex_last_sync_at")
        .eq("id", user.org_id)
        .maybe_single()
        .execute()
    )
    if not org.data:
        raise HTTPException(404, "Organization not found.")
    d = org.data
    return AutoflexStatus(
        enabled=bool(d.get("autoflex_enabled")),
        api_url=d.get("autoflex_api_url"),
        last_sync_at=d.get("autoflex_last_sync_at"),
    )
