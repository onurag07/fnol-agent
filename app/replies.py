"""All user-facing text lives here as fixed templates. The LLM never writes a reply, so it cannot promise coverage or invent facts."""
from datetime import date

GREETING = "Hello! I can record a health insurance claim intimation for a hospital admission. It takes about a minute."
EMERGENCY = "If this is a medical emergency, please call 112 or go to the nearest hospital first. We can record the claim intimation afterwards."
COVERAGE = ("I cannot confirm coverage, approval or claim amounts in this chat. The claims team reviews every claim against your policy terms "
            "after the documents are submitted.")
STATUS = "I can only record new claim intimations here. For the status of an existing claim, please use your insurer's policy portal or contact the claims team."
REPHRASE = "Sorry, I did not understand that. Could you say it in a different way?"
BLOCKED = "I can only help with claim intimation. Please answer the question about your claim."
HANDOFF = "I have asked the claims team to call you back. Your reference is {tid}. They will take it from here."
LOCKED = "I could not verify the policy details, so I have stopped here. I have asked the claims team to contact you. Reference: {tid}."
INACTIVE = "The claims team needs to check the status of this policy. I have raised a callback request. Reference: {tid}."
CLOSED = "Your claim intimation is already recorded. Reference: {tid}. Send NEW if you want to record another one."
TOO_LONG = "This chat has become long, so I have asked the claims team to call you back. Reference: {tid}."
ASK_CHANGE = "Tell me what to change, for example: 'hospital is City Care Hospital, Noida' or 'phone 9876543210'."

QUESTIONS = {
    "policy_number": "Please share your policy number (it looks like RHP12345678).",
    "verify_last4": "For security, please send the last 4 digits of the mobile number registered with this policy.",
    "patient_name": "Who is the patient? Send the name as on the policy, or say 'myself'.",
    "hospitalisation_type": "Is this an emergency admission or a planned one?",
    "admission_date": "What is the admission date? For example 14/12/2026, or say 'today'.",
    "hospital_name": "Which hospital is the patient admitted to, or going to be admitted to?",
    "hospital_city": "In which city is the hospital?",
    "reason": "In a few words, what is the reason for hospitalisation?",
    "contact_number": "Which mobile number should the claims team call? (10 digits)",
}


def summary(s: dict, network: bool) -> str:
    d = date.fromisoformat(s["admission_date"]).strftime("%d %b %Y")
    return ("Please check these details:\n"
            f"- Policy: {s['policy_number']}\n- Patient: {s['patient_name']}\n- Type: {s['hospitalisation_type'].title()}\n"
            f"- Admission date: {d}\n- Hospital: {s['hospital_name']}, {s['hospital_city']} "
            f"({'network hospital' if network else 'not found in our network list'})\n"
            f"- Reason: {s['reason']}\n- Contact: {s['contact_number']}\n"
            "Reply YES to submit, or tell me what to change.")


def ticket(tid: str, late: bool, steps: list[str], contact: str) -> str:
    out = f"Your claim intimation is recorded. Reference: {tid}.\n"
    if late:
        out += "Note: this intimation is later than the usual timeline in the policy. The claims team will review it.\n"
    out += "Next steps:\n" + "\n".join(f"{i}. {t}" for i, t in enumerate(steps, 1))
    out += f"\nThe claims team will contact you on {contact}. This is only a record of your intimation, not a confirmation of coverage or approval."
    return out
