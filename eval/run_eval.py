"""Scripted-conversation evaluation (offline, mock NLU): did the agent reach the right ticket with the right facts, and in how many turns?
Run:  python -m eval.run_eval      (set LLM_BACKEND=bedrock to evaluate a real model's NLU)"""
import json
import os
import tempfile
from datetime import date

os.environ.setdefault("AUDIT_PATH", os.path.join(tempfile.mkdtemp(), "audit.jsonl"))
from app.agent import FNOLAgent  # noqa: E402
from app.nlu import BedrockNLU, MockNLU  # noqa: E402
from app.store import Store  # noqa: E402
from app.config import settings  # noqa: E402

TODAY = date(2026, 12, 14)
POL, HOSP = json.load(open("data/policies.json")), json.load(open("data/network_hospitals.json"))
WA = "919811122233"
CONVOS = [
    {"name": "step by step, emergency", "phone": None, "msgs": ["hi", "RHP12345678", "2233", "Sunita", "emergency", "today", "City Care Hospital, Noida", "chest pain", "9811122233", "yes"],
     "expect": {"patient_name": "Sunita Kumar", "hospitalisation_type": "emergency", "admission_date": "2026-12-14", "network_hospital": True, "late": False}},
    {"name": "everything in one message", "phone": None, "msgs": ["Policy RHP12345678, emergency, admitted today at City Care Hospital, Noida for chest pain", "2233", "Rakesh", "9811122233", "yes"],
     "expect": {"patient_name": "Rakesh Kumar", "hospitalisation_type": "emergency", "admission_date": "2026-12-14", "network_hospital": True, "late": False}},
    {"name": "WhatsApp number auto-verified, planned", "phone": WA, "msgs": ["RHP12345678", "myself", "planned", "22/12/2026", "Sanjeevani Hospital, Prayagraj", "knee replacement", "yes"],
     "expect": {"patient_name": "Rakesh Kumar", "hospitalisation_type": "planned", "admission_date": "2026-12-22", "network_hospital": True, "late": False}},
    {"name": "Hinglish confirm and 'aaj'", "phone": WA, "msgs": ["RHP12345678", "Aarav", "emergency", "aaj", "Metro Heart Institute, Delhi", "bukhar", "haan"],
     "expect": {"patient_name": "Aarav Kumar", "hospitalisation_type": "emergency", "admission_date": "2026-12-14", "network_hospital": True, "late": False}},
    {"name": "late intimation, non-network", "phone": WA, "msgs": ["RHP12345678", "Sunita", "emergency", "10/12/2026", "Green Valley Clinic, Noida", "fracture", "yes"],
     "expect": {"patient_name": "Sunita Kumar", "hospitalisation_type": "emergency", "admission_date": "2026-12-10", "network_hospital": False, "late": True}},
    {"name": "wrong name then correction, then change hospital", "phone": WA, "msgs": ["RHP12345678", "Ramesh", "Sunita", "planned", "20/12/2026", "City Care Hospital, Noida", "surgery", "no", "hospital is Sanjeevani Hospital, Prayagraj", "yes"],
     "expect": {"patient_name": "Sunita Kumar", "hospitalisation_type": "planned", "admission_date": "2026-12-20", "network_hospital": True, "late": False}},
]
nlu = BedrockNLU() if settings.llm_backend == "bedrock" else MockNLU()
done = fields_ok = turns = 0
for i, c in enumerate(CONVOS):
    a = FNOLAgent(nlu, Store(":memory:"), POL, HOSP, today=lambda: TODAY)
    r = None
    for m in c["msgs"]:
        r = a.handle(f"eval-{i:04d}", m, channel_phone=c["phone"])
    ok = False
    if r and r["ticket_id"]:
        t = a.store.get_ticket(r["ticket_id"])["payload"]
        got = {k: t[k] for k in ("patient_name", "hospitalisation_type", "admission_date", "network_hospital")} | {"late": "LATE_INTIMATION" in t["flags"]}
        ok = got == c["expect"]
        done += 1
    fields_ok += ok
    turns += len(c["msgs"])
    print(f"  {'OK ' if ok else 'BAD'} {c['name']:<52} ticket={'yes' if r and r['ticket_id'] else 'no'}  user turns={len(c['msgs'])}")
print(f"tickets created: {done}/{len(CONVOS)}   all fields correct: {fields_ok}/{len(CONVOS)}   avg user turns: {turns / len(CONVOS):.1f}")
