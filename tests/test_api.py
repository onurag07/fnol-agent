import hashlib
import hmac
import json

from fastapi.testclient import TestClient

from app.api import app

c = TestClient(app)
H = {"x-api-key": "k"}


def sign(body: bytes) -> dict:
    return {"x-hub-signature-256": "sha256=" + hmac.new(b"testsecret", body, hashlib.sha256).hexdigest(), "content-type": "application/json"}


def wa(text=None, mid="wamid.A", typ="text", frm="919811122233"):
    msg = {"from": frm, "id": mid, "type": typ}
    if text is not None:
        msg["text"] = {"body": text}
    return json.dumps({"object": "whatsapp_business_account", "entry": [{"changes": [{"value": {"messages": [msg]}}]}]}).encode()


def test_health_and_auth():
    assert c.get("/health").json()["status"] == "ok"
    assert c.post("/chat", json={"session_id": "api-sess-01", "message": "hi"}).status_code == 401
    assert c.post("/chat", json={"session_id": "bad id!", "message": "hi"}, headers=H).status_code == 422


def test_chat_to_ticket_and_ops_endpoints():
    sid = "api-sess-02"
    for m in ("RHP12345678", "2233", "myself", "emergency", "today", "City Care Hospital, Noida", "fever", "9811122233"):
        r = c.post("/chat", json={"session_id": sid, "message": m}, headers=H).json()
    assert r["phase"] == "confirming"
    r = c.post("/chat", json={"session_id": sid, "message": "yes"}, headers=H).json()
    tid = r["ticket_id"]
    assert tid and c.get(f"/tickets/{tid}").status_code == 401
    t = c.get(f"/tickets/{tid}", headers=H).json()
    assert t["kind"] == "FNOL" and t["payload"]["network_hospital"] is True
    assert any(x["id"] == tid for x in c.get("/tickets", headers=H).json())
    assert c.get("/tickets/NOPE", headers=H).status_code == 404


def test_whatsapp_webhook_verification_handshake():
    ok = c.get("/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "verifytok", "hub.challenge": "12345"})
    assert ok.status_code == 200 and ok.text == "12345"
    assert c.get("/webhook/whatsapp", params={"hub.mode": "subscribe", "hub.verify_token": "nope", "hub.challenge": "1"}).status_code == 403


def test_whatsapp_webhook_signature_flow_dedupe_and_non_text():
    body = wa("RHP12345678", mid="wamid.T1")
    assert c.post("/webhook/whatsapp", content=body, headers={"content-type": "application/json"}).status_code == 403
    assert c.post("/webhook/whatsapp", content=body, headers={**sign(b"other"), }).status_code == 403
    r = c.post("/webhook/whatsapp", content=body, headers=sign(body)).json()
    assert "patient" in r["replies"][0]["reply"].lower()      # sender number matched registered mobile: no last-4 question
    assert c.post("/webhook/whatsapp", content=body, headers=sign(body)).json()["replies"] == []   # Meta retry is ignored
    img = wa(typ="image", mid="wamid.T2")
    assert "only read text" in c.post("/webhook/whatsapp", content=img, headers=sign(img)).json()["replies"][0]["reply"]
