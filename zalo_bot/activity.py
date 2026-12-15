"""Local delivery ledger for the desktop dashboard. Never save message bodies or keys."""
import re
import sqlite3
import time
from collections import Counter
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime

from zalo_bot.schedules import VIETNAM


@dataclass(frozen=True)
class Entry:
    created: int
    state: str
    unit: str
    target: str
    channel: str
    detail: str
    live: bool = False


def record(db, entry, key=None):
    db.execute("""CREATE TABLE IF NOT EXISTS desktop_events(
        ref TEXT UNIQUE, created INTEGER, state TEXT, unit TEXT, target TEXT,
        channel TEXT, detail TEXT, live INTEGER)""")
    db.execute("INSERT OR IGNORE INTO desktop_events VALUES (?,?,?,?,?,?,?,?)",
               (key, entry.created, entry.state, entry.unit, entry.target,
                entry.channel, entry.detail, entry.live))


def manual_result(path, unit, group, state, detail):
    event = Entry(int(time.time()), state, unit, group, "Thủ công", detail, True)
    path.parent.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(path, timeout=.25)) as db, db:
        record(db, event)


def rejected(db, key, row, group, live, detail):
    code = row.get("unit") if isinstance(row, dict) else None
    unit = code if isinstance(code, str) and re.fullmatch(r"[\w./-]{1,70}", code) else ""
    record(db, Entry(int(time.time()), "ERROR", unit, group, "Google Sheets", detail, live), key)


@dataclass
class Snapshot:
    totals: Counter
    pending: int
    series: list
    recent: list


def snapshot(path, now, interval, length):
    """Bucket by request time in Vietnam. History limits never truncate the totals."""
    offset = 7 * 3600
    start = ((now + offset) // interval - length + 1) * interval - offset
    midnight = int(datetime.fromtimestamp(now, VIETNAM).replace(hour=0, minute=0, second=0, microsecond=0).timestamp())
    result = Snapshot(Counter(), 0, [(start + i * interval, Counter()) for i in range(length)], [])
    if not path.is_file():
        return result
    with closing(sqlite3.connect(path.resolve().as_uri() + "?mode=ro", uri=True, timeout=.4)) as db:
        db.execute("BEGIN")
        tables = {name for name, in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
        parts = []
        if "jobs" in tables:
            source = "'Google Sheets'"
            if "schedules" in tables:
                source = "CASE WHEN id IN (SELECT id FROM schedules) THEN 'Hẹn giờ' ELSE 'Google Sheets' END"
            parts.append(f"SELECT created,state,unit,target,{source} AS channel,detail,live FROM jobs")
        if "schedules" in tables:
            result.pending = db.execute(
                "SELECT count(*) FROM schedules WHERE state IN ('PLANNED','DUE') AND wanted IS NOT 0"
            ).fetchone()[0]
            parts.append("""SELECT updated AS created,state,unit,target,'Hẹn giờ' AS channel,detail,live
                            FROM schedules WHERE state!='DISPATCHED'""")
        if "desktop_events" in tables:
            parts.append("SELECT created,state,unit,target,channel,detail,live FROM desktop_events")
        if not parts:
            return result
        events = "(" + " UNION ALL ".join(parts) + ")"
        result.recent = [Entry(*r) for r in db.execute(f"SELECT * FROM {events} ORDER BY created DESC LIMIT 500")]
        for stamp, state, count in db.execute(
            f"""SELECT created,state,count(*) FROM {events} WHERE live=1 AND created BETWEEN ? AND ?
                AND state IN ('SENT','ERROR','REVIEW','MISSED','EXPIRED') GROUP BY created,state""",
            (min(start, midnight), now)
        ):
            if state in ("MISSED", "EXPIRED"):
                state = "ERROR"
            if stamp >= midnight:
                result.totals[state] += count
            if stamp >= start:
                result.series[(stamp-start)//interval][1][state] += count
    return result
