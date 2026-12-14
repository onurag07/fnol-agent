"""WhatsApp Cloud API adapter: webhook signature check, payload parsing, outbound send. Inbound parsing/signature are unit-tested;
outbound send needs real Meta credentials and has not been run against Meta."""
import hashlib
import hmac

import httpx

from .config import settings


def verify_signature(body: bytes, header: str | None, secret: str) -> bool:
    if not secret or not header:
        return False
    expected = "sha256=" + hmac.new(secret.encode(), body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)


def parse_inbound(payload: dict) -> list[dict]:
    out = []
    for entry in payload.get("entry", []):
        for ch in entry.get("changes", []):
            for m in ch.get("value", {}).get("messages", []) or []:
                out.append({"from": m.get("from", ""), "id": m.get("id"), "type": m.get("type"),
                            "text": (m.get("text") or {}).get("body") if m.get("type") == "text" else None})
    return out


def send_text(to: str, body: str) -> None:
    url = f"https://graph.facebook.com/{settings.wa_api_version}/{settings.wa_phone_number_id}/messages"
    r = httpx.post(url, headers={"Authorization": f"Bearer {settings.wa_access_token}"}, timeout=10,
                   json={"messaging_product": "whatsapp", "to": to, "type": "text", "text": {"body": body[:4000]}})
    r.raise_for_status()
