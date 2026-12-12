"""Copy the supplier-loop rows (options, drafts, sends, replies, updates, events) from one database to another.

    python scripts/loop_carry_over.py <source.sqlite> <target.sqlite>

Keeps proposals in their state (the Hwaseong 4500318980/1 update stays `proposed`), copies every read reply
into `messages` so GET /api/messages/{id} serves it, and never overwrites rows already in the target.
"""
import sqlite3
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
from backend import supplier_loop as sl  # noqa: E402
from backend.db import connect  # noqa: E402

TABLES = ["loop_options", "loop_drafts", "loop_sends", "loop_replies", "loop_updates", "loop_state"]


def main(src: str, dst: str) -> None:
    s = sqlite3.connect(src)
    s.row_factory = sqlite3.Row
    t = connect(dst)
    sl.init(t)
    for table in TABLES:
        rows = s.execute(f"SELECT * FROM {table}").fetchall()
        for r in rows:
            cols = r.keys()
            t.execute(f"INSERT OR IGNORE INTO {table}({','.join(cols)}) VALUES ({','.join('?' * len(cols))})", tuple(r))
        print(f"{table}: {len(rows)}")
    events = [e for e in s.execute("SELECT case_id, type, actor, at, detail_json FROM loop_events ORDER BY id").fetchall()
              if not (e["type"] == "replies_checked" and '"new": 0' in e["detail_json"])]  # empty background checks
    if not t.execute("SELECT 1 FROM loop_events LIMIT 1").fetchone():
        t.executemany("INSERT INTO loop_events(case_id, type, actor, at, detail_json) VALUES (?,?,?,?,?)", [tuple(e) for e in events])
    print(f"loop_events: {len(events)}")
    for r in s.execute("SELECT * FROM loop_replies").fetchall():
        t.execute("INSERT OR IGNORE INTO messages(id, thread_id, sender, recipient, date, subject, body, origin, case_id, copied_at) "
                  "VALUES (?,?,?,?,?,?,?,?,?,?)", (r["message_id"], None, r["sender"], None, r["received_at"], r["subject"],
                                                    r["body"], r["origin"], r["case_id"], sl.now_iso()))
    print("messages:", t.execute("SELECT COUNT(*) FROM messages").fetchone()[0])


if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit(__doc__)
    main(sys.argv[1], sys.argv[2])
