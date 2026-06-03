"""Admin-facing WhatsApp endpoints: connect (QR), status, disconnect, and human
takeover. All protected by JWT; mutating actions require the 'admin' role.

QR durability: the WhatsApp socket lives on WaSender's infra. We persist the
session id + API key, so our restarts never require a re-scan — `connect` returns
'connected' (no QR) whenever the session is already live.
"""
import asyncio
import logging
import secrets

from fastapi import APIRouter, Depends, HTTPException

from app.config import get_settings
from app.middleware.auth import CurrentUser, get_current_user, require_role
from app.models.schemas import (
    AgentReply,
    ConversationModeUpdate,
    WhatsAppConnect,
    WhatsAppConnectResponse,
    WhatsAppStatus,
)
from app.services import wasender
from app.utils.supabase_client import get_svc, vault_read, vault_write

router = APIRouter(tags=["WhatsApp"])
logger = logging.getLogger(__name__)


@router.post("/whatsapp/connect", response_model=WhatsAppConnectResponse, summary="Connect WhatsApp / get QR")
async def connect(body: WhatsAppConnect, user: CurrentUser = require_role("admin")) -> WhatsAppConnectResponse:
    s = get_settings()
    if not s.wasender_pat or not s.public_base_url:
        raise HTTPException(503, "WhatsApp integration is not configured on the server.")

    svc = get_svc()
    org = await asyncio.to_thread(
        lambda: svc.table("organizations")
        .select("id, name, wasender_session_id, wasender_webhook_secret_id")
        .eq("id", user.org_id)
        .maybe_single()
        .execute()
    )
    if not org.data:
        raise HTTPException(404, "Organization not found.")
    org = org.data
    session_id = org.get("wasender_session_id")

    # If a session_id is stored, verify it still exists in WaSender.
    # Free-tier accounts can have sessions deleted externally; treat 404 as no session.
    if session_id:
        try:
            await wasender.get_session(session_id)
        except Exception:
            logger.warning("Stored session %s no longer exists in WaSender — resetting", session_id)
            await asyncio.to_thread(
                lambda: svc.table("organizations")
                .update({"wasender_session_id": None, "wasender_status": "disconnected"})
                .eq("id", org["id"])
                .execute()
            )
            session_id = None
        else:
            # Session alive — re-push our stored secret to WaSender so both sides match.
            # This fixes any mismatch caused by WaSender auto-generating a different secret.
            webhook_url = f"{s.public_base_url.rstrip('/')}/ragbridge/webhook/wasender/{session_id}"
            stored_secret_id = org.get("wasender_webhook_secret_id")
            stored_secret = await vault_read(stored_secret_id) if stored_secret_id else None
            if not stored_secret:
                stored_secret = secrets.token_hex(32)
                new_id = await vault_write(f"wasender_whsecret_{org['id']}", stored_secret)
                await asyncio.to_thread(
                    lambda: svc.table("organizations")
                    .update({"wasender_webhook_secret_id": new_id})
                    .eq("id", org["id"])
                    .execute()
                )
            await wasender.update_session(
                session_id,
                webhook_url=webhook_url,
                webhook_enabled=True,
                webhook_events=["messages.upsert", "session.status"],
                webhook_secret=stored_secret,
            )
            logger.info("Re-synced webhook secret for existing session %s org=%s", session_id, org["id"])

    # First-time connect (or after stale reset): create/reuse the WaSender session.
    if not session_id:
        created = await wasender.create_session(org["name"], body.phone_number)
        session_id = created["id"]
        secret = secrets.token_hex(32)
        webhook_url = f"{s.public_base_url.rstrip('/')}/ragbridge/webhook/wasender/{session_id}"
        await wasender.update_session(
            session_id,
            webhook_url=webhook_url,
            webhook_enabled=True,
            webhook_events=["messages.upsert", "session.status"],
            webhook_secret=secret,
        )
        secret_id = await vault_write(f"wasender_whsecret_{org['id']}", secret)
        await asyncio.to_thread(
            lambda: svc.table("organizations")
            .update(
                {
                    "wasender_session_id": session_id,
                    "wasender_webhook_secret_id": secret_id,
                    "wasender_status": "connecting",
                }
            )
            .eq("id", org["id"])
            .execute()
        )

    # Already connected (e.g. after a restart) → no QR needed.
    detail = await wasender.get_session(session_id)
    if detail.get("status") == "connected":
        return WhatsAppConnectResponse(session_id=session_id, status="connected")

    await wasender.connect_session(session_id)
    try:
        qr = await wasender.get_qr(session_id)
    except Exception:
        qr = ""
    return WhatsAppConnectResponse(session_id=session_id, status="connecting", qr=qr or None)


@router.get("/whatsapp/status", response_model=WhatsAppStatus, summary="WhatsApp connection status")
async def status(user: CurrentUser = Depends(get_current_user)) -> WhatsAppStatus:
    svc = get_svc()
    org = await asyncio.to_thread(
        lambda: svc.table("organizations")
        .select("wasender_session_id, wasender_status")
        .eq("id", user.org_id)
        .maybe_single()
        .execute()
    )
    if not org.data:
        raise HTTPException(404, "Organization not found.")

    sid = org.data.get("wasender_session_id")
    live_status = org.data.get("wasender_status")
    phone = None
    if sid and get_settings().wasender_pat:
        try:
            detail = await wasender.get_session(sid)
            live_status = detail.get("status") or live_status
            phone = detail.get("phone_number")
        except Exception:
            logger.exception("Live status fetch failed for session %s", sid)
    return WhatsAppStatus(status=live_status or "disconnected", session_id=sid, phone_number=phone)


@router.delete("/whatsapp/disconnect", summary="Disconnect WhatsApp session")
async def disconnect(user: CurrentUser = require_role("admin")) -> dict:
    svc = get_svc()
    org = await asyncio.to_thread(
        lambda: svc.table("organizations")
        .select("wasender_session_id")
        .eq("id", user.org_id)
        .maybe_single()
        .execute()
    )
    sid = org.data.get("wasender_session_id") if org.data else None
    if sid and get_settings().wasender_pat:
        try:
            await wasender.disconnect_session(sid)
        except Exception:
            logger.exception("WaSender disconnect failed for session %s", sid)
    await asyncio.to_thread(
        lambda: svc.table("organizations")
        .update({"wasender_status": "disconnected"})
        .eq("id", user.org_id)
        .execute()
    )
    return {"disconnected": True}


# --- Human takeover ---

@router.patch("/whatsapp/conversations/{conversation_id}", summary="Switch a conversation between AI and human")
async def set_mode(
    conversation_id: str,
    body: ConversationModeUpdate,
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    svc = get_svc()
    res = await asyncio.to_thread(
        lambda: svc.table("conversations")
        .update({"mode": body.mode})
        .eq("id", conversation_id)
        .eq("org_id", user.org_id)
        .execute()
    )
    if not res.data:
        raise HTTPException(404, "Conversation not found.")
    logger.info("Conversation %s → mode=%s | org=%s", conversation_id, body.mode, user.org_id)
    return {"conversation_id": conversation_id, "mode": body.mode}


@router.post("/whatsapp/conversations/{conversation_id}/messages", summary="Agent sends a WhatsApp reply")
async def agent_reply(
    conversation_id: str,
    body: AgentReply,
    user: CurrentUser = Depends(get_current_user),
) -> dict:
    if not body.content.strip():
        raise HTTPException(422, "content must not be empty.")
    svc = get_svc()

    conv = await asyncio.to_thread(
        lambda: svc.table("conversations")
        .select("id, wa_thread_id")
        .eq("id", conversation_id)
        .eq("org_id", user.org_id)
        .maybe_single()
        .execute()
    )
    if not conv.data:
        raise HTTPException(404, "Conversation not found.")

    org = await asyncio.to_thread(
        lambda: svc.table("organizations")
        .select("wasender_api_key_id")
        .eq("id", user.org_id)
        .maybe_single()
        .execute()
    )
    api_key_id = org.data.get("wasender_api_key_id") if org.data else None
    api_key = await vault_read(api_key_id) if api_key_id else None
    if not api_key:
        raise HTTPException(409, "WhatsApp is not connected for this organization.")

    await asyncio.to_thread(
        lambda: svc.table("messages")
        .insert(
            {
                "conversation_id": conversation_id,
                "org_id": user.org_id,
                "role": "agent",
                "content": body.content,
            }
        )
        .execute()
    )

    to = (conv.data["wa_thread_id"] or "").split("@")[0]
    await wasender.send_text(api_key, to, body.content)
    logger.info("Agent reply sent | conv=%s | org=%s", conversation_id, user.org_id)
    return {"conversation_id": conversation_id, "sent": True}
