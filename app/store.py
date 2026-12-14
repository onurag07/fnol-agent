"""SQLite persistence: conversation sessions, claim tickets, and processed WhatsApp message ids (idempotency)."""
import json
import sqlite3
import threading
import time
from pathlib import Path


class Store:
    def __init__(self, path: str):
        if path != ":memory:":
            Path(path).parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(path, check_same_thread=False)
        self.lock = threading.Lock()
        with self.db:
            self.db.executescript("""
              CREATE TABLE IF NOT EXISTS sessions(id TEXT PRIMARY KEY, state TEXT, updated REAL);
              CREATE TABLE IF NOT EXISTS tickets(id TEXT PRIMARY KEY, session_id TEXT, kind TEXT, status TEXT, priority TEXT, payload TEXT, created REAL);
              CREATE TABLE IF NOT EXISTS seen(msg_id TEXT PRIMARY KEY, ts REAL);""")

    def load_session(self, sid):
        with self.lock:
            r = self.db.execute("SELECT state FROM sessions WHERE id=?", (sid,)).fetchone()
        return json.loads(r[0]) if r else None

    def save_session(self, sid, state):
        with self.lock, self.db:
            self.db.execute("INSERT INTO sessions VALUES(?,?,?) ON CONFLICT(id) DO UPDATE SET state=excluded.state, updated=excluded.updated",
                            (sid, json.dumps(state), time.time()))

    def add_ticket(self, tid, sid, kind, priority, payload):
        with self.lock, self.db:
            self.db.execute("INSERT INTO tickets VALUES(?,?,?,?,?,?,?)", (tid, sid, kind, "open", priority, json.dumps(payload), time.time()))

    def get_ticket(self, tid):
        with self.lock:
            r = self.db.execute("SELECT id,kind,status,priority,payload,created FROM tickets WHERE id=?", (tid,)).fetchone()
        return {"id": r[0], "kind": r[1], "status": r[2], "priority": r[3], "payload": json.loads(r[4]), "created": r[5]} if r else None

    def list_tickets(self, status="open"):
        with self.lock:
            rows = self.db.execute("SELECT id,kind,priority,created FROM tickets WHERE status=? ORDER BY created DESC LIMIT 200", (status,)).fetchall()
        return [{"id": r[0], "kind": r[1], "priority": r[2], "created": r[3]} for r in rows]

    def seen(self, msg_id: str) -> bool:
        """True if this message id was already processed. WhatsApp retries webhooks, so this prevents duplicate turns."""
        with self.lock, self.db:
            cur = self.db.execute("INSERT OR IGNORE INTO seen VALUES(?,?)", (msg_id, time.time()))
        return cur.rowcount == 0
