"""Persistent appointments. Only Apps Script can supply the fresh row at dispatch."""
import re
import sqlite3
import time
from contextlib import closing
from datetime import datetime, timedelta, timezone

from fastapi import HTTPException

VIETNAM = timezone(timedelta(hours=7))
POLL_GRACE = 120


def init_schedules(db):
    db.execute("""CREATE TABLE IF NOT EXISTS schedules (
        id TEXT PRIMARY KEY, source TEXT NOT NULL, tab TEXT NOT NULL, row_number INTEGER NOT NULL,
        unit TEXT NOT NULL, target TEXT NOT NULL, live INTEGER NOT NULL, due INTEGER NOT NULL,
        wanted INTEGER, state TEXT NOT NULL, detail TEXT NOT NULL, updated INTEGER NOT NULL)""")
    db.execute("""CREATE UNIQUE INDEX IF NOT EXISTS active_schedule ON schedules(source,unit)
                  WHERE state IN ('PLANNED','DUE')""")


def valid_time(value, now):
    return type(value) is int and now < value < 253402275600 and value % 60 == 0


def plan_action(db, data, request_id, groups, live, started, sources):
    now = int(time.time())
    source = data["spreadsheetId"] + "/" + data["gid"]
    action = data["action"]
    if action == "POLL":
        # A batch already picked up on time may wait behind other units in the single sender.
        db.execute("""UPDATE schedules SET state=CASE WHEN due<? OR due<? THEN 'EXPIRED' ELSE 'DUE' END,
                      updated=? WHERE state IN ('PLANNED','DUE') AND due<=? AND wanted IS NULL
                      AND (state='PLANNED' OR due<?)""", (started, now-POLL_GRACE, now, now, started))
        # Apps Script polls once for all tabs, using the first tab's credentials.
        allowed = {("/".join(pair), groups[pair[0]]) for pair in sources}
        plans = []
        for row in db.execute("""SELECT id,source,target,unit,due,wanted,state,row_number AS idx
                   FROM schedules WHERE live=? AND state IN ('PLANNED','DUE','EXPIRED')
                   AND (wanted IS NOT NULL OR state!='PLANNED') ORDER BY due,updated,id""", (live,)):
            if (row["source"], row["target"]) in allowed:
                plan = dict(row)
                del plan["target"]
                plans.append(plan)
        active = db.execute("SELECT count(*) FROM schedules WHERE state IN ('PLANNED','DUE','EXPIRED')").fetchone()[0]
        return {"active": active, "plans": plans}

    group = groups[data["spreadsheetId"]]
    old = db.execute("SELECT * FROM schedules WHERE id=?", (request_id,)).fetchone()
    if old and (old["source"], old["target"], old["live"]) != (source, group, live):
        raise HTTPException(409)
    if old and old["state"] not in ("PLANNED", "DUE", "EXPIRED"):
        raise HTTPException(409)
    row = data["row"]
    if action == "CLOSE_PLAN":
        if old:
            state = row["state"]
            if state not in ("CANCELLED", "MISSED", "ERROR"):
                raise HTTPException(400)
            db.execute("UPDATE schedules SET state=?,detail=?,wanted=NULL,updated=? WHERE id=?",
                       (state, str(row["detail"])[:200], now, request_id))
        return {"state": "OK"}

    due, index, unit, tab = row["due"], row["index"], row["unit"], row["tab"]
    if (not valid_time(due, now) or type(index) is not int or index < 2
            or not re.fullmatch(r"[\w][\w./-]{1,69}", unit) or not any(c.isdigit() for c in unit)
            or not isinstance(tab, str) or not 1 <= len(tab) <= 100):
        return {"state": "ERROR", "detail": "Kiểm tra mã căn và giờ hẹn trong tương lai."}
    if old and (old["unit"] != unit or old["wanted"] == 0):
        raise HTTPException(409)
    try:
        db.execute("""INSERT INTO schedules VALUES (?,?,?,?,?,?,?,?,NULL,'PLANNED','',?)
                      ON CONFLICT(id) DO UPDATE SET due=excluded.due, row_number=excluded.row_number,
                      tab=excluded.tab, wanted=NULL, state='PLANNED',updated=excluded.updated""",
                   (request_id, source, tab, index, unit, group, live, due, now))
    except sqlite3.IntegrityError:
        return {"state": "ERROR", "detail": "Căn đã có lịch trên tab này."}
    return {"state": "PLANNED"}


def check_plan(db, data, request_id, group, live):
    plan = db.execute("SELECT * FROM schedules WHERE id=?", (request_id,)).fetchone()
    if not plan and data.get("planDue") is None:
        return
    if (not plan or plan["state"] != "DUE" or plan["wanted"] is not None
            or plan["due"] != data.get("planDue") or plan["due"] > time.time()
            or plan["unit"] != data["row"]["unit"] or plan["target"] != group or plan["live"] != live
            or plan["source"] != data["spreadsheetId"] + "/" + data["gid"]):
        raise HTTPException(409)


def list_schedules(path):
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path)) as db:
        db.row_factory = sqlite3.Row
        if not db.execute("SELECT 1 FROM sqlite_master WHERE name='schedules'").fetchone():
            return []
        return [dict(r) for r in db.execute("""SELECT s.*,coalesce(j.state,s.state) AS status,
            coalesce(j.detail,s.detail) AS message FROM schedules s LEFT JOIN jobs j ON j.id=s.id
            WHERE s.state IN ('PLANNED','DUE','EXPIRED') OR s.updated>?
            ORDER BY s.state NOT IN ('PLANNED','DUE','EXPIRED'), s.due""", (time.time()-7*86400,))]


def change_schedule(path, item, wanted):
    now = int(time.time())
    if wanted != 0 and not valid_time(wanted, now):
        raise ValueError("Chọn giờ Việt Nam trong tương lai.")
    with closing(sqlite3.connect(path, isolation_level=None)) as db:
        result = db.execute("""UPDATE schedules SET wanted=?,updated=? WHERE id=? AND due=?
                               AND state IN ('PLANNED','DUE') AND wanted IS NULL""",
                            (wanted, now, item["id"], item["due"]))
        if not result.rowcount:
            raise ValueError("Lịch đã thay đổi hoặc đang gửi. Kiểm tra lại.")


def local_time(seconds):
    return datetime.fromtimestamp(seconds, VIETNAM).strftime("%d/%m/%Y %H:%M")
