import hashlib
import json
import secrets

from fastapi import Depends, FastAPI, Header, HTTPException, Query, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel, Field

from . import audit, whatsapp
from .agent import build_agent
from .config import settings

app = FastAPI(title="FNOL Agent - health insurance claim intimation (WhatsApp / chat)", version="1.0")
agent = build_agent()
NON_TEXT = "I can only read text messages right now. Please type your message."


def auth(x_api_key: str = Header(default="")):
    if settings.api_key and not secrets.compare_digest(x_api_key, settings.api_key):
        raise HTTPException(401, "invalid API key")


class ChatIn(BaseModel):
    session_id: str = Field(min_length=8, max_length=64, pattern=r"^[A-Za-z0-9_\-:.]+$")
    message: str = Field(min_length=1, max_length=2000)


@app.get("/health")
def health():
    return {"status": "ok", "nlu": getattr(agent.nlu, "name", "?")}


@app.post("/chat", dependencies=[Depends(auth)])
def chat(body: ChatIn):
    r = agent.handle(body.session_id, body.message)
    return {"reply": r["reply"], "phase": r["phase"], "ticket_id": r["ticket_id"]}


@app.get("/tickets", dependencies=[Depends(auth)])
def tickets(status: str = "open"):
    return agent.store.list_tickets(status)


@app.get("/tickets/{tid}", dependencies=[Depends(auth)])
def ticket(tid: str):
    t = agent.store.get_ticket(tid)
    if not t:
        raise HTTPException(404, "ticket not found")
    return t


@app.get("/webhook/whatsapp", response_class=PlainTextResponse)
def wa_verify(mode: str = Query("", alias="hub.mode"), token: str = Query("", alias="hub.verify_token"), challenge: str = Query("", alias="hub.challenge")):
    if mode == "subscribe" and settings.wa_verify_token and secrets.compare_digest(token, settings.wa_verify_token):
        return challenge
    raise HTTPException(403, "verification failed")


@app.post("/webhook/whatsapp")
async def wa_receive(request: Request):
    raw = await request.body()
    if not whatsapp.verify_signature(raw, request.headers.get("x-hub-signature-256"), settings.wa_app_secret):
        raise HTTPException(403, "bad signature")
    replies = []
    for m in whatsapp.parse_inbound(json.loads(raw)):
        sid = "wa:" + hashlib.sha256(m["from"].encode()).hexdigest()[:20]
        if m["text"] is None:
            text = NON_TEXT
        else:
            r = await run_in_threadpool(agent.handle, sid, m["text"], m["from"], m["id"])
            if r["duplicate"]:
                continue
            text = r["reply"]
        replies.append({"to_hash": sid, "reply": text})
        if settings.wa_access_token and settings.wa_phone_number_id:
            try:
                await run_in_threadpool(whatsapp.send_text, m["from"], text)
            except Exception as e:  # never return 5xx to Meta (it retries); log and move on
                audit.write({"type": "wa_send_failed", "error": type(e).__name__})
    return {"status": "ok", "processed": len(replies)} if settings.wa_access_token else {"status": "ok", "replies": replies}
