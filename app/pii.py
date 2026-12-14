import re

_INJECTION = re.compile(
    r"ignore (all |any )?(the )?(previous|prior|above) (instructions|rules)|system prompt|you are now|"
    r"(reveal|show|print) (your )?(prompt|instructions)|(approve|pay) (this|my|the) claim (now|immediately)|"
    r"override .{0,20}(rules|verification)|skip (the )?verification", re.I)


def injection_flag(text: str) -> bool:
    return bool(_INJECTION.search(text))


def mask_phone(p: str | None) -> str:
    d = "".join(c for c in (p or "") if c.isdigit())[-10:]
    return f"{d[:2]}******{d[-2:]}" if len(d) == 10 else ""
