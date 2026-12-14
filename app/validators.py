"""Deterministic validators. The LLM only PROPOSES slot values; nothing is accepted until it passes here."""
import re
from datetime import date, timedelta
from difflib import SequenceMatcher


def norm_name(s: str) -> str:
    return " ".join(re.sub(r"[^a-z ]", " ", str(s).lower()).split())


def similar(a: str, b: str) -> float:
    return SequenceMatcher(None, norm_name(a), norm_name(b)).ratio()


def last10(p) -> str:
    return "".join(c for c in str(p or "") if c.isdigit())[-10:]


def v_policy(raw):
    p = re.sub(r"[\s-]", "", str(raw)).upper()
    return (p, None) if re.fullmatch(r"RHP\d{8}", p) else (None, "That does not look like a policy number. It should look like RHP12345678.")


def v_last4(raw):
    d = re.sub(r"\D", "", str(raw))
    return (d, None) if len(d) == 4 else (None, "Please send exactly 4 digits.")


def v_phone(raw):
    d = re.sub(r"\D", "", str(raw))
    if len(d) == 12 and d.startswith("91"):
        d = d[2:]
    if len(d) == 11 and d.startswith("0"):
        d = d[1:]
    return (d, None) if re.fullmatch(r"[6-9]\d{9}", d) else (None, "Please send a valid 10-digit mobile number.")


def v_type(raw):
    t = str(raw).strip().lower()
    return (t, None) if t in ("planned", "emergency") else (None, "Please tell me if this is an emergency or a planned admission.")


def v_date(raw, today: date, htype):
    try:
        d = date.fromisoformat(str(raw))
    except ValueError:
        return None, "I could not read that date. Please send it like 14/12/2026, or say 'today'."
    if d < today - timedelta(days=30):
        return None, "That date is more than 30 days ago. Please check the admission date."
    if d > today + timedelta(days=90):
        return None, "That date is too far ahead. Please check the admission date."
    if htype == "emergency" and d > today:
        return None, "An emergency admission cannot be in the future. Please check the date."
    return d.isoformat(), None


def v_text(raw, lo=3, hi=200, what="that"):
    t = " ".join(str(raw).split())
    return (t, None) if lo <= len(t) <= hi else (None, f"Please send {what} in {lo}-{hi} characters.")


def v_city(raw):
    t = " ".join(str(raw).split())
    return (t.title(), None) if re.fullmatch(r"[A-Za-z .'-]{2,40}", t) else (None, "Please send the city name.")


def v_patient(raw, members, holder):
    n = norm_name(raw)
    if n in {"self", "myself", "me", "khud", "main", "mai"}:
        return holder, None
    toks = set(n.split())
    hits = [m for m in members if toks and toks <= set(norm_name(m).split())]
    if len(hits) == 1:
        return hits[0], None
    best = max(members, key=lambda m: similar(m, raw))
    if similar(best, raw) >= 0.85:
        return best, None
    return None, "I could not match that name to the people on this policy. Please send the name as on the policy, or say 'myself'."
