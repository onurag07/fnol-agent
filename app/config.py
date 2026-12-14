import os
from dataclasses import dataclass


@dataclass(frozen=True)
class Settings:
    llm_backend: str = os.getenv("LLM_BACKEND", "mock")           # mock | bedrock
    aws_region: str = os.getenv("AWS_REGION", "ap-south-1")
    bedrock_model_id: str = os.getenv("BEDROCK_MODEL_ID", "")     # id / inference profile from the Bedrock console
    db_path: str = os.getenv("FNOL_DB", "data/fnol.db")
    audit_path: str = os.getenv("AUDIT_PATH", "audit/audit.jsonl")
    policies_path: str = os.getenv("POLICIES_PATH", "data/policies.json")
    hospitals_path: str = os.getenv("HOSPITALS_PATH", "data/network_hospitals.json")
    api_key: str = os.getenv("API_KEY", "")
    wa_verify_token: str = os.getenv("WA_VERIFY_TOKEN", "")
    wa_app_secret: str = os.getenv("WA_APP_SECRET", "")
    wa_access_token: str = os.getenv("WA_ACCESS_TOKEN", "")
    wa_phone_number_id: str = os.getenv("WA_PHONE_NUMBER_ID", "")
    wa_api_version: str = os.getenv("WA_API_VERSION", "v21.0")     # confirm the current Graph API version in Meta docs
    planned_notice_days: int = int(os.getenv("PLANNED_NOTICE_DAYS", "2"))        # per product wording (synthetic)
    emergency_window_days: int = int(os.getenv("EMERGENCY_WINDOW_DAYS", "1"))
    max_turns: int = int(os.getenv("MAX_TURNS", "40"))
    max_msg_chars: int = int(os.getenv("MAX_MSG_CHARS", "600"))


settings = Settings()
