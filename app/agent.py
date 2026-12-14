"""FNOL agent: LangGraph state machine. The LLM understands (NLU); code decides (validation, identity check, rules, tickets);
replies come from fixed templates."""
import hashlib
import json
import re
import threading
import uuid
from datetime import date
from typing import TypedDict

from langgraph.graph import END, START, StateGraph

from . import audit, replies, rules
from .config import settings
from .nlu import INTENTS, SLOT_KEYS, SYSTEM, BedrockNLU, MockNLU, build_user, parse_json
from .pii import injection_flag
from .store import Store
from .validators import last10, v_city, v_date, v_last4, v_patient, v_phone, v_policy, v_text, v_type

SLOT_ORDER = ("policy_number", "verify_last4", "patient_name", "hospitalisation_type", "admission_date",
              "hospital_name", "hospital_city", "reason", "contact_number")
EMERGENCY_RX = re.compile(r"chest pain|unconscious|not breathing|heart attack|stroke|heavy bleeding|ambulance|seizure", re.I)
NEW_RX = re.compile(r"^\s*(new|new claim|another|naya)\s*$", re.I)


def new_session(sid: str, channel_phone=None) -> dict:
    return {"id": sid, "phase": "collecting", "raw": {"contact_number": last10(channel_phone)} if channel_phone else {}, "slots": {},
            "expected": "policy_number", "verified_policy": None, "verified": False, "verify_fails": 0, "strikes": 0,
            "turns": 0, "channel_phone": channel_phone, "ticket_id": None, "emergency_notice": False}


class State(TypedDict, total=False):
    sess: dict
    msg: str
    nlu: dict
    notes: list
    errors: dict
    reply: str


class FNOLAgent:
    def __init__(self, nlu, store: Store, policies: dict, hospitals: list, today=date.today):
        self.nlu, self.store, self.policies, self.hospitals, self.today = nlu, store, policies, hospitals, today
        self.locks: dict[str, threading.Lock] = {}
        self.graph = self._build()

    # ---------------- nodes ----------------
    def n_guard(self, s: State):
        sess, msg, notes = s["sess"], s["msg"], []
        sess["turns"] += 1
        if sess["phase"] in ("done", "handoff", "locked"):
            if sess["phase"] == "done" and NEW_RX.match(msg):
                keep = sess["channel_phone"]
                sess.clear(); sess.update(new_session(sess.get("id") or "", keep))
                notes.append("restart")
            else:
                notes.append("closed")
        elif sess["turns"] > settings.max_turns:
            self._ticket(sess, "CALLBACK", "CONVERSATION_TOO_LONG"); notes.append("too_long")
        elif len(msg) > settings.max_msg_chars or injection_flag(msg):
            sess["strikes"] += 1; notes.append("blocked")
            if sess["strikes"] >= 2:
                self._ticket(sess, "CALLBACK", "SUSPICIOUS_INPUT"); notes.append("handoff")
        return {"sess": sess, "notes": notes}

    def after_guard(self, s: State):
        return "respond" if {"closed", "blocked", "too_long"} & set(s["notes"]) else "nlu"

    def n_nlu(self, s: State):
        sess, out = s["sess"], None
        user = build_user(s["msg"], sess["expected"], self.today(), sess["phase"])
        for _ in range(2):
            try:
                out = parse_json(self.nlu.complete(SYSTEM, user))
                break
            except Exception:
                out = None
        notes = list(s["notes"])
        if not isinstance(out, dict):
            return {"nlu": {"intent": "other", "slots": {}, "confirm": None}, "notes": notes + ["nlu_failed"]}
        slots = out.get("slots") if isinstance(out.get("slots"), dict) else {}
        return {"nlu": {"intent": out.get("intent") if out.get("intent") in INTENTS else "other",
                        "slots": {k: str(v)[:200] for k, v in slots.items() if k in SLOT_KEYS and v not in (None, "")},
                        "confirm": out.get("confirm") if isinstance(out.get("confirm"), bool) else None}, "notes": notes}

    def n_apply(self, s: State):
        sess, nlu, notes, msg = s["sess"], s["nlu"], list(s["notes"]), s["msg"]
        if EMERGENCY_RX.search(msg) and not sess["emergency_notice"]:
            notes.append("emergency_notice"); sess["emergency_notice"] = True
        intent = nlu["intent"]
        if intent == "human":
            self._ticket(sess, "CALLBACK", "USER_REQUESTED"); return {"sess": sess, "notes": notes + ["handoff"], "errors": {}}
        if intent == "coverage_question":
            notes.append("coverage")
        elif intent == "status_question":
            notes.append("status")
        elif intent == "greeting" and not nlu["slots"]:
            notes.append("greeting")
        if sess["phase"] == "confirming" and not nlu["slots"]:
            if nlu["confirm"] is True:
                self._ticket(sess, "FNOL"); return {"sess": sess, "notes": notes + ["ticket"], "errors": {}}
            if nlu["confirm"] is False:
                sess["phase"], sess["expected"] = "collecting", None
                return {"sess": sess, "notes": notes + ["ask_change"], "errors": {}}
        sess["raw"].update(nlu["slots"])
        errors = self._validate(sess)
        if sess["verify_fails"] >= 3:
            self._ticket(sess, "CALLBACK", "VERIFICATION_FAILED"); sess["phase"] = "locked"
            return {"sess": sess, "notes": notes + ["locked"], "errors": {}}
        if sess["verified"] and self.policies[sess["slots"]["policy_number"]]["status"] != "active":
            self._ticket(sess, "CALLBACK", "POLICY_NOT_ACTIVE"); return {"sess": sess, "notes": notes + ["inactive"], "errors": {}}
        missing = self._missing(sess)
        sess["phase"], sess["expected"] = ("collecting", missing[0]) if missing else ("confirming", None)
        return {"sess": sess, "notes": notes, "errors": errors}

    def n_respond(self, s: State):
        sess, notes, errors, parts = s["sess"], s["notes"], s.get("errors", {}), []
        tid = sess["ticket_id"]
        if "emergency_notice" in notes: parts.append(replies.EMERGENCY)
        if "blocked" in notes and "handoff" not in notes: parts.append(replies.BLOCKED)
        if "coverage" in notes: parts.append(replies.COVERAGE)
        if "status" in notes: parts.append(replies.STATUS)
        if "nlu_failed" in notes: parts.append(replies.REPHRASE)
        terminal = None
        if "ticket" in notes:
            t = self.store.get_ticket(tid)["payload"]
            terminal = replies.ticket(tid, "LATE_INTIMATION" in t["flags"], t["next_steps"], t["contact_number"])
        elif "locked" in notes: terminal = replies.LOCKED.format(tid=tid)
        elif "inactive" in notes: terminal = replies.INACTIVE.format(tid=tid)
        elif "too_long" in notes: terminal = replies.TOO_LONG.format(tid=tid)
        elif "handoff" in notes: terminal = replies.HANDOFF.format(tid=tid)
        elif "closed" in notes: terminal = {"done": replies.CLOSED, "locked": replies.LOCKED}.get(sess["phase"], replies.HANDOFF).format(tid=tid)
        if terminal:
            parts.append(terminal)
        else:
            if "greeting" in notes or (sess["turns"] == 1 and not sess["slots"] and not errors and not parts): parts.append(replies.GREETING)
            parts += list(errors.values())[:2]
            if "ask_change" in notes: parts.append(replies.ASK_CHANGE)
            elif sess["phase"] == "confirming":
                st = sess["slots"]
                parts.append(replies.summary(st, rules.is_network(self.hospitals, st["hospital_name"], st["hospital_city"])))
            elif sess["expected"]:
                parts.append(replies.QUESTIONS[sess["expected"]])
        return {"reply": "\n\n".join(parts)}

    def _build(self):
        g = StateGraph(State)
        for name, fn in (("guard", self.n_guard), ("nlu", self.n_nlu), ("apply", self.n_apply), ("respond", self.n_respond)):
            g.add_node(name, fn)
        g.add_edge(START, "guard")
        g.add_conditional_edges("guard", self.after_guard, {"respond": "respond", "nlu": "nlu"})
        g.add_edge("nlu", "apply"); g.add_edge("apply", "respond"); g.add_edge("respond", END)
        return g.compile()

    # ---------------- deterministic core ----------------
    def _validate(self, sess: dict) -> dict:
        raw, slots, errors, today = sess["raw"], {}, {}, self.today()
        pol = None
        if "policy_number" in raw:
            v, e = v_policy(raw["policy_number"])
            rec = self.policies.get(v) if v else None
            if e or rec is None:
                errors["policy_number"] = e or "I could not match that policy number. Please check it and send it again."
                raw.pop("policy_number")
            else:
                slots["policy_number"], pol = v, rec
        verified = False
        if pol:
            if sess["channel_phone"] and last10(sess["channel_phone"]) == pol["registered_mobile"]:
                verified = True
            if "verify_last4" in raw:
                v, e = v_last4(raw.pop("verify_last4"))
                if e:
                    errors["verify_last4"] = e
                elif v == pol["registered_mobile"][-4:]:
                    sess["verified_policy"] = slots["policy_number"]
                else:  # only real mismatches count towards the lock-out, not typos in format
                    sess["verify_fails"] += 1
                    errors["verify_last4"] = "Those digits do not match our records."
            verified = verified or sess["verified_policy"] == slots["policy_number"]
        sess["verified"] = verified
        if verified:  # nothing about the policy is touched or revealed before identity is verified
            for slot in SLOT_ORDER[2:]:
                if slot not in raw:
                    continue
                r = raw[slot]
                if slot == "patient_name": v, e = v_patient(r, pol["members"], pol["holder"])
                elif slot == "hospitalisation_type": v, e = v_type(r)
                elif slot == "admission_date": v, e = v_date(r, today, slots.get("hospitalisation_type"))
                elif slot == "hospital_name": v, e = v_text(r, 3, 80, "the hospital name")
                elif slot == "hospital_city": v, e = v_city(r)
                elif slot == "reason": v, e = v_text(r, 3, 200, "the reason")
                else: v, e = v_phone(r)
                if e:
                    errors[slot] = e; raw.pop(slot)
                else:
                    slots[slot] = v
        sess["slots"] = slots
        return errors

    def _missing(self, sess: dict) -> list:
        s = sess["slots"]
        if "policy_number" not in s: return ["policy_number"]
        if not sess["verified"]: return ["verify_last4"]
        return [k for k in SLOT_ORDER[2:] if k not in s]

    def _ticket(self, sess: dict, kind: str, reason: str | None = None) -> str:
        s, today = sess["slots"], self.today()
        htype = s.get("hospitalisation_type")
        payload = {"kind": kind, "reason_code": reason, "channel": "whatsapp" if sess["channel_phone"] else "chat",
                   "policy_number": s.get("policy_number") if sess["verified"] else None, "patient_name": s.get("patient_name"),
                   "hospitalisation_type": htype, "admission_date": s.get("admission_date"), "hospital_name": s.get("hospital_name"),
                   "hospital_city": s.get("hospital_city"), "admission_reason": s.get("reason"),
                   "contact_number": s.get("contact_number") or last10(sess["channel_phone"]) or None,
                   "intimated_on": today.isoformat(), "flags": [], "next_steps": []}
        if kind == "FNOL":
            net = rules.is_network(self.hospitals, s["hospital_name"], s["hospital_city"])
            prio, flags = rules.priority(htype, s["reason"])
            if rules.late_intimation(htype, date.fromisoformat(s["admission_date"]), today):
                flags.append("LATE_INTIMATION")
            payload.update(network_hospital=net, flags=flags, next_steps=rules.next_steps(htype, net))
        else:
            prio, payload["flags"] = "HIGH" if reason in ("VERIFICATION_FAILED", "SUSPICIOUS_INPUT") else "NORMAL", [reason]
        tid = f"{'FNOL' if kind == 'FNOL' else 'CALLBACK'}-{today:%Y%m%d}-{uuid.uuid4().hex[:6].upper()}"
        self.store.add_ticket(tid, sess["id"], kind, prio, payload)
        sess["ticket_id"], sess["phase"] = tid, ("done" if kind == "FNOL" else "handoff")
        audit.write({"type": "ticket", "ticket_id": tid, "kind": kind, "priority": prio, "flags": payload["flags"]})
        return tid

    # ---------------- public ----------------
    def handle(self, session_id: str, message: str, channel_phone=None, message_id=None) -> dict:
        if message_id and self.store.seen(message_id):
            return {"duplicate": True, "reply": None}
        with self.locks.setdefault(session_id, threading.Lock()):
            sess = self.store.load_session(session_id) or new_session(session_id, channel_phone)
            sess["id"] = session_id
            out = self.graph.invoke({"sess": sess, "msg": message.strip(), "notes": []})
            self.store.save_session(session_id, out["sess"])
        sh = out["sess"]
        audit.write({"type": "turn", "session": hashlib.sha256(session_id.encode()).hexdigest()[:12], "intent": out.get("nlu", {}).get("intent"),
                     "phase": sh["phase"], "filled": sorted(sh["slots"]), "error_slots": sorted(out.get("errors", {})),
                     "notes": out["notes"], "msg_len": len(message), "msg_sha": hashlib.sha256(message.encode()).hexdigest()[:12]})
        return {"reply": out["reply"], "phase": sh["phase"], "ticket_id": sh["ticket_id"], "duplicate": False}


def build_agent(store: Store | None = None, nlu=None, today=date.today) -> FNOLAgent:
    return FNOLAgent(nlu or (BedrockNLU() if settings.llm_backend == "bedrock" else MockNLU()),
                     store or Store(settings.db_path),
                     json.load(open(settings.policies_path)), json.load(open(settings.hospitals_path)), today)
