import json
import os
import sys

from .config import settings


def write(record: dict) -> None:
    """Append-only audit line. Logs hashes, lengths, slot NAMES and issue codes: never message text or phone numbers."""
    line = json.dumps(record, ensure_ascii=False, default=str)
    print(line, file=sys.stdout, flush=True)
    os.makedirs(os.path.dirname(settings.audit_path) or ".", exist_ok=True)
    with open(settings.audit_path, "a", encoding="utf-8") as f:
        f.write(line + "\n")
