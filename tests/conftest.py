import os
import tempfile

os.environ["AUDIT_PATH"] = os.path.join(tempfile.mkdtemp(), "audit.jsonl")
os.environ["FNOL_DB"] = os.path.join(tempfile.mkdtemp(), "fnol.db")
os.environ["WA_APP_SECRET"] = "testsecret"
os.environ["WA_VERIFY_TOKEN"] = "verifytok"
os.environ["WA_ACCESS_TOKEN"] = ""
os.environ["API_KEY"] = "k"
