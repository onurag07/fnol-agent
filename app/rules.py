"""Deterministic business rules for the intimation ticket. Never computed by the LLM."""
import re
from datetime import date

from .config import settings
from .validators import norm_name, similar

CRITICAL = re.compile(r"\b(icu|ventilator|critical|unconscious|cardiac arrest|heart attack|stroke)\b", re.I)


def is_network(hospitals: list[dict], name: str, city: str) -> bool:
    for h in hospitals:
        if similar(h["city"], city) >= 0.85 and (similar(h["name"], name) >= 0.82 or norm_name(h["name"]) in norm_name(name)):
            return True
    return False


def late_intimation(htype: str, admission: date, today: date) -> bool:
    """Planned: must be intimated at least N days before admission. Emergency: within N days after admission."""
    if htype == "planned":
        return (admission - today).days < settings.planned_notice_days
    return (today - admission).days > settings.emergency_window_days


def priority(htype: str, reason: str) -> tuple[str, list[str]]:
    flags = []
    if CRITICAL.search(reason or ""):
        flags.append("URGENT_CALLBACK")
    return ("HIGH" if htype == "emergency" or flags else "NORMAL"), flags


def next_steps(htype: str, network: bool) -> list[str]:
    steps = ["Keep the original hospital bills, discharge summary and investigation reports."]
    steps.append("Show your health card at the hospital insurance desk. Network hospitals normally raise the cashless request themselves."
                 if network else
                 "This hospital may not be in our network, so you may need to pay first and submit the claim form with documents for reimbursement.")
    if htype == "planned":
        steps.append("Ask the hospital for a written cost estimate before admission.")
    return steps
