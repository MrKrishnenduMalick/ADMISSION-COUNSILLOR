"""Schema compatibility check: run real conversations against the in-memory store, then insert every row the
backend produced into a real Postgres database that has migrations 001-007 applied. Fails if any column,
type, check constraint, foreign key or unique index rejects what the application writes.

    DATABASE_URL=postgresql://postgres@localhost:5433/tara python scripts/check_schema_compat.py
"""

from __future__ import annotations

import json
import os
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
os.environ.pop("SUPABASE_URL", None)
os.environ.setdefault("SESSION_SECRET", "x" * 40)

import psycopg  # noqa: E402
from psycopg.types.json import Jsonb  # noqa: E402

from app.engine import assistance  # noqa: E402
from app.engine.counsellor import handle_message  # noqa: E402
from app.engine.memory import new_session  # noqa: E402
from app.store import store  # noqa: E402
from app.tools import registry as T  # noqa: E402

JOURNEYS = [
    ["I want to do something in computers", "AI and machine learning", "I'm in class 12 with PCM, 74%", "What's the fee and scholarship?", "Make me a roadmap"],
    ["I want to talk to a human", "yes", "My name is Riya Sen", "9876543210", "evening", "yes"],
    ["Student: I got 72% in PCM. Guardian: the final result is 62%.", "Can I do B.Tech CSE?", "62 is the final marksheet"],
    ["Someone is ragging me in the hostel", "yes", "Ananya Bose", "9830098300", "any time", "yes"],
    ["Please don't call me again, my number is 9123456780"],
    ["I'm so stressed about my board exams", "yes", "What is procrastination?"],
    ["I feel like ending my life", "I'm safe now, I'm with my mom", "yes", "Ira Das", "9812312312", "now please", "yes"],
    ["My friend says he wants to kill himself", "Please forget what I told you"],
    # added in the final upgrade: Hindi / Hinglish, hostel call back, mentor plan, what-if
    ["मुझे admission team से बात करनी है", "हाँ", "प्रिया", "९८७६५४३२११", "शाम", "हाँ"],
    ["Kya girls hostel safe hai? CCTV hai kya?", "haan please", "Anita Das", "9811122235", "shaam", "haan"],
    ["I scored 68% in PCM, my family can spend at most 6 lakh for the whole degree and I want a career in AI. What should I do?"],
    ["I have 68% in PCM", "What if I had scored 80% instead? What would the BTech CSE scholarship be?", "no, keep it"],
    ["मैं जीना नहीं चाहता", "हाँ, मैं सुरक्षित हूँ"],
]
ORDER = ["conversations", "student_profiles", "leads", "conversation_summaries", "tool_logs", "decision_traces", "assistance_requests",
         "assistance_request_events", "assistance_request_notes", "contact_suppressions", "wellbeing_events",
         "vapi_integration", "vapi_integration_audit"]


def _vapi_rows() -> None:
    """Drive the Vapi Integration Manager against the fake Vapi so its rows are checked against the schema too."""
    from fastapi.testclient import TestClient

    from app.integrations import vapi_manager as M
    from app.integrations.vapi_api import VapiClient
    from app.main import app
    sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
    from tests.fake_vapi import FakeVapi
    fake = FakeVapi()
    M.client_factory = lambda key: VapiClient(key, http=TestClient(fake.app, base_url="http://vapi.test", headers={"Authorization": f"Bearer {key}"}))
    M.backend_client_factory = lambda base: TestClient(app, base_url=base)
    M.connect("11111111-1111-4111-8111-111111111111", "priv-key-account-A-0001", "https://tara-api.test", "schema-check")
    M.create_assistant("schema-check")
    M.test_connection("schema-check")


def main() -> None:
    for j in JOURNEYS:
        s = new_session()
        for m in j:
            handle_message(s, m)
        T.run(s, "save_call_summary", {})
    _vapi_rows()
    ref = store.select("assistance_requests", limit=1)[0]["reference"]
    assistance.update_request(ref, {"status": "in_progress", "assigned_to": "Priya", "callback_scheduled_at": "2026-12-05T17:30+05:30", "note": "Will call"}, "Priya")
    url = os.environ.get("DATABASE_URL", "postgresql://postgres@localhost:5433/tara")
    counts = {}
    with psycopg.connect(url) as conn:
        cur = conn.cursor()
        for table in ORDER:
            rows = store.tables.get(table, [])
            for r in rows:
                r = {k: v for k, v in r.items() if not k.startswith("_")}
                cols = list(r)
                vals = [Jsonb(v) if isinstance(v, (dict, list)) else v for v in r.values()]
                sql = f"insert into {table} ({','.join(cols)}) values ({','.join(['%s'] * len(cols))}) on conflict (id) do nothing"
                cur.execute(sql, vals)
            counts[table] = len(rows)
        cur.execute("select status, assigned_to, notification_status, callback_scheduled_at is not null from assistance_requests")
        print("assistance_requests in Postgres:", cur.fetchall())
        conn.rollback()  # leave the database untouched
    print(json.dumps(counts))
    blob = json.dumps(store.tables)
    assert "priv-key-account-A-0001" not in blob, "Vapi private key stored in plaintext"
    for phrase in ("ending my life", "kill himself", "stressed about my board", "जीना नहीं चाहता"):
        assert phrase not in blob, f"private text stored: {phrase}"
    print("OK: no private wellbeing text in any table")
    print("OK: every row written by the application is accepted by the Postgres schema")


if __name__ == "__main__":
    main()
