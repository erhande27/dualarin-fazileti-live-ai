"""Persistent management layer for Dualarin Fazileti LIVE AI."""
from __future__ import annotations

import csv
import io
import json
import os
import re
import sqlite3
import time
import unicodedata
from typing import Any

from fastapi import APIRouter, Header, HTTPException, Query
from fastapi.responses import StreamingResponse
from pydantic import BaseModel, Field

DB_PATH = os.getenv("LIVE_AI_DB_PATH", os.path.join(os.path.dirname(__file__), "data", "live_ai.sqlite3"))
router = APIRouter(prefix="/api/management", tags=["management"])

SOURCES = [
    {"id":"quran-21-87","kind":"quran","title":"Sıkıntı anında Hz. Yunus'un duası","text":"Lâ ilâhe illâ ente sübhâneke innî küntü mine'z-zâlimîn.","reference":"Kur'an-ı Kerim, Enbiyâ 21:87","url":"https://quran.com/21/87","verified":True},
    {"id":"quran-2-286","kind":"quran","title":"Güç yetirilemeyen yük için dua","text":"Rabbenâ ve lâ tuhammilnâ mâ lâ tâkate lenâ bih.","reference":"Kur'an-ı Kerim, Bakara 2:286","url":"https://quran.com/2/286","verified":True},
    {"id":"hadith-good-word","kind":"hadith","title":"Güzel söz sadakadır","text":"Güzel söz sadakadır.","reference":"Sahih al-Bukhari 2989; Sahih Muslim 1009","url":"https://sunnah.com/bukhari:2989","verified":True},
    {"id":"hadith-mercy","kind":"hadith","title":"Merhamet","text":"Merhamet etmeyene merhamet olunmaz.","reference":"Sahih al-Bukhari 5997; Sahih Muslim 2318","url":"https://sunnah.com/bukhari:5997","verified":True},
]

PRAYER_TERMS = ("dua", "dua eder misiniz", "dua edin", "duanızı", "amin", "şifa", "şifa diliyorum", "ameliyat", "hastam", "hasta", "rahmetli", "vefat", "sınav", "iş bul", "evlat", "çocuğum", "annem", "babam", "eşim", "borç", "hayırlı haber")
QUESTION_TERMS = ("?", "nasıl", "neden", "ne zaman", "hangi", "kaç", "kim", "nerede", "sahih mi", "kaynağı")
GREETING_TERMS = ("selam", "merhaba", "hayırlı", "hoş geld")

class ClosingConnection(sqlite3.Connection):
    """SQLite connection that also closes after its transaction context exits."""

    def __exit__(self, exc_type, exc_value, traceback):
        try:
            return super().__exit__(exc_type, exc_value, traceback)
        finally:
            self.close()


def connect() -> sqlite3.Connection:
    os.makedirs(os.path.dirname(DB_PATH) or ".", exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=15, factory=ClosingConnection)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA journal_mode=WAL")
        db.execute("PRAGMA foreign_keys=ON")
    except Exception:
        db.close()
        raise
    return db

def init_db() -> None:
    with connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS events(
          id INTEGER PRIMARY KEY AUTOINCREMENT, remote_id INTEGER UNIQUE,
          type TEXT NOT NULL, ts REAL NOT NULL, payload TEXT NOT NULL,
          category TEXT, created_at REAL NOT NULL
        );
        CREATE TABLE IF NOT EXISTS prayers(
          id INTEGER PRIMARY KEY AUTOINCREMENT, event_id INTEGER,
          user TEXT NOT NULL, username TEXT, text TEXT NOT NULL,
          status TEXT NOT NULL DEFAULT 'pending', created_at REAL NOT NULL,
          updated_at REAL NOT NULL, FOREIGN KEY(event_id) REFERENCES events(id)
        );
        CREATE TABLE IF NOT EXISTS drafts(
          id INTEGER PRIMARY KEY AUTOINCREMENT, event_id INTEGER,
          user TEXT NOT NULL, source_text TEXT NOT NULL, category TEXT NOT NULL,
          draft TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'pending',
          created_at REAL NOT NULL, updated_at REAL NOT NULL,
          FOREIGN KEY(event_id) REFERENCES events(id)
        );
        CREATE TABLE IF NOT EXISTS notes(
          id INTEGER PRIMARY KEY AUTOINCREMENT, body TEXT NOT NULL,
          created_at REAL NOT NULL
        );
        CREATE INDEX IF NOT EXISTS idx_events_ts ON events(ts);
        CREATE INDEX IF NOT EXISTS idx_prayers_status ON prayers(status);
        CREATE INDEX IF NOT EXISTS idx_drafts_status ON drafts(status);
        """)
        count = db.execute("SELECT COUNT(*) FROM content_library").fetchone()[0] if _table_exists(db, "content_library") else 0
        db.execute("""CREATE TABLE IF NOT EXISTS content_library(
          id TEXT PRIMARY KEY, kind TEXT NOT NULL, title TEXT NOT NULL,
          text TEXT NOT NULL, reference TEXT NOT NULL, url TEXT NOT NULL,
          verified INTEGER NOT NULL DEFAULT 0
        )""")
        for item in SOURCES:
            db.execute("""INSERT OR IGNORE INTO content_library
              (id,kind,title,text,reference,url,verified) VALUES(?,?,?,?,?,?,?)""",
              (item["id"],item["kind"],item["title"],item["text"],item["reference"],item["url"],1))
        db.commit()

def _table_exists(db: sqlite3.Connection, name: str) -> bool:
    return db.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name=?", (name,)).fetchone() is not None

def _normalize_comment(text: str) -> str:
    value = unicodedata.normalize("NFKC", str(text or "")).casefold()
    return re.sub(r"\s+", " ", value).strip()


def _contains_term(value: str, term: str) -> bool:
    # Unicode-aware word boundaries prevent matches such as "amin" in "vitamin".
    return re.search(r"(?<!\w)" + re.escape(term) + r"(?!\w)", value) is not None


def classify_comment(text: str) -> str:
    value = _normalize_comment(text)
    if any(_contains_term(value, term) for term in PRAYER_TERMS):
        return "prayer"
    if "?" in value or any(
        _contains_term(value, term) for term in QUESTION_TERMS if term != "?"
    ):
        return "question"
    if any(_contains_term(value, term) for term in GREETING_TERMS):
        return "greeting"
    return "general"

def make_draft(user: str, text: str, category: str) -> str:
    if category == "prayer":
        return f"{user}, Allah gönlünüzden geçeni hakkınızda hayırlı eylesin. Talebinizi dua listemize aldık. Rabbim size kolaylık ve ferahlık versin."
    if category == "question":
        return "Sorunuz için teşekkür ederiz. Yanlış bilgi vermemek adına güvenilir kaynağı kontrol edip paylaşacağız."
    if category == "greeting":
        return f"Aleykümselâm {user}, hoş geldiniz. Rabbim gönlünüze huzur, hanenize bereket versin."
    return f"{user}, güzel katkınız için teşekkür ederiz. Rabbim hayırlara vesile kılsın."

def record_event(item: dict[str, Any]) -> None:
    init_db()
    kind = str(item.get("type", "unknown"))
    payload = dict(item)
    category = classify_comment(str(item.get("comment", ""))) if kind == "comment" else None
    now = time.time()
    with connect() as db:
        cur = db.execute("""INSERT OR IGNORE INTO events(remote_id,type,ts,payload,category,created_at)
          VALUES(?,?,?,?,?,?)""", (item.get("id"),kind,float(item.get("ts",now)),json.dumps(payload,ensure_ascii=False),category,now))
        if cur.rowcount and kind == "comment":
            user = str(item.get("user") or "İzleyici")[:80]
            username = str(item.get("username") or "")[:80]
            comment = str(item.get("comment") or "")[:500]
            event_id = cur.lastrowid
            draft = make_draft(user, comment, category or "general")
            db.execute("""INSERT INTO drafts(event_id,user,source_text,category,draft,created_at,updated_at)
              VALUES(?,?,?,?,?,?,?)""", (event_id,user,comment,category or "general",draft,now,now))
            if category == "prayer":
                db.execute("""INSERT INTO prayers(event_id,user,username,text,created_at,updated_at)
                  VALUES(?,?,?,?,?,?)""", (event_id,user,username,comment,now,now))
        db.commit()

def list_persisted_events(since: int = 0, limit: int = 100) -> list[dict[str, Any]]:
    """Return durable events after the caller's remote event-id cursor."""
    init_db()
    cursor = max(0, int(since))
    page_size = max(1, min(int(limit), 500))
    with connect() as db:
        rows = db.execute(
            """SELECT remote_id, type, ts, payload, category
               FROM events
               WHERE remote_id IS NOT NULL AND remote_id > ?
               ORDER BY remote_id ASC LIMIT ?""",
            (cursor, page_size),
        ).fetchall()
    result: list[dict[str, Any]] = []
    for row in rows:
        item = json.loads(row["payload"])
        item.update({
            "id": row["remote_id"],
            "type": row["type"],
            "ts": row["ts"],
            "category": row["category"],
        })
        result.append(item)
    return result


def _auth(x_api_key: str | None) -> None:
    expected = os.getenv("LIVE_AI_API_KEY", "").strip()
    if not expected or x_api_key != expected:
        raise HTTPException(status_code=401, detail="Invalid or missing LIVE_AI_API_KEY")

class StatusUpdate(BaseModel):
    status: str = Field(pattern="^(pending|answered|archived)$")

class DraftUpdate(BaseModel):
    draft: str = Field(min_length=1, max_length=1000)
    status: str = Field(default="pending", pattern="^(pending|approved|dismissed)$")

class NoteCreate(BaseModel):
    body: str = Field(min_length=1, max_length=4000)

@router.get("/overview")
def overview(x_api_key: str | None = Header(default=None)):
    _auth(x_api_key); init_db()
    with connect() as db:
        counts = {r["type"]:r["n"] for r in db.execute("SELECT type,COUNT(*) n FROM events GROUP BY type")}
        prayers = db.execute("SELECT COUNT(*) FROM prayers WHERE status='pending'").fetchone()[0]
        drafts = db.execute("SELECT COUNT(*) FROM drafts WHERE status='pending'").fetchone()[0]
        latest = [dict(r) for r in db.execute("SELECT id,type,ts,category,payload FROM events ORDER BY id DESC LIMIT 12")]
    for row in latest:
        row["payload"] = json.loads(row["payload"])
    return {"counts":counts,"pending_prayers":prayers,"pending_drafts":drafts,"latest":latest,"database":"sqlite-wal"}

@router.get("/prayers")
def list_prayers(status: str = Query(default="pending", pattern="^(pending|answered|archived|all)$"), limit: int = 200, x_api_key: str | None = Header(default=None)):
    _auth(x_api_key); init_db()
    limit = max(1,min(limit,500))
    with connect() as db:
        sql = "SELECT * FROM prayers" + ("" if status=="all" else " WHERE status=?") + " ORDER BY id DESC LIMIT ?"
        rows = db.execute(sql, (limit,) if status=="all" else (status,limit)).fetchall()
    return {"items":[dict(r) for r in rows]}

@router.patch("/prayers/{prayer_id}")
def update_prayer(prayer_id: int, body: StatusUpdate, x_api_key: str | None = Header(default=None)):
    _auth(x_api_key); init_db()
    with connect() as db:
        cur=db.execute("UPDATE prayers SET status=?,updated_at=? WHERE id=?",(body.status,time.time(),prayer_id))
        if not cur.rowcount: raise HTTPException(status_code=404,detail="Prayer request not found")
        db.commit()
    return {"ok":True,"id":prayer_id,"status":body.status}

@router.get("/drafts")
def list_drafts(status: str = Query(default="pending", pattern="^(pending|approved|dismissed|all)$"), limit: int = 200, x_api_key: str | None = Header(default=None)):
    _auth(x_api_key); init_db()
    limit=max(1,min(limit,500))
    with connect() as db:
        sql="SELECT * FROM drafts"+("" if status=="all" else " WHERE status=?")+" ORDER BY id DESC LIMIT ?"
        rows=db.execute(sql,(limit,) if status=="all" else (status,limit)).fetchall()
    return {"items":[dict(r) for r in rows]}

@router.patch("/drafts/{draft_id}")
def update_draft(draft_id: int, body: DraftUpdate, x_api_key: str | None = Header(default=None)):
    _auth(x_api_key); init_db()
    with connect() as db:
        cur=db.execute("UPDATE drafts SET draft=?,status=?,updated_at=? WHERE id=?",(body.draft,body.status,time.time(),draft_id))
        if not cur.rowcount: raise HTTPException(status_code=404,detail="Draft not found")
        db.commit()
    return {"ok":True,"id":draft_id,"status":body.status}

@router.get("/content")
def content_library(x_api_key: str | None = Header(default=None)):
    _auth(x_api_key); init_db()
    with connect() as db:
        rows=db.execute("SELECT id,kind,title,text,reference,url,verified FROM content_library ORDER BY kind,title").fetchall()
    return {"items":[dict(r) for r in rows]}

@router.get("/reports")
def reports(days: int = Query(default=30, ge=1, le=365), x_api_key: str | None = Header(default=None)):
    _auth(x_api_key); init_db()
    since=time.time()-days*86400
    with connect() as db:
        totals={r["type"]:r["n"] for r in db.execute("SELECT type,COUNT(*) n FROM events WHERE ts>=? GROUP BY type",(since,))}
        gifts=db.execute("SELECT json_extract(payload,'$.gift') gift, SUM(CAST(json_extract(payload,'$.quantity') AS INTEGER)) quantity FROM events WHERE type='gift' AND ts>=? GROUP BY gift ORDER BY quantity DESC",(since,)).fetchall()
        top_users=db.execute("SELECT json_extract(payload,'$.user') user,COUNT(*) events FROM events WHERE ts>=? GROUP BY user ORDER BY events DESC LIMIT 10",(since,)).fetchall()
        daily=db.execute("SELECT date(ts,'unixepoch','localtime') day, type, COUNT(*) count FROM events WHERE ts>=? GROUP BY day,type ORDER BY day",(since,)).fetchall()
    return {"days":days,"totals":totals,"gifts":[dict(r) for r in gifts],"top_users":[dict(r) for r in top_users],"daily":[dict(r) for r in daily]}

@router.post("/notes")
def save_note(body: NoteCreate, x_api_key: str | None = Header(default=None)):
    _auth(x_api_key); init_db()
    with connect() as db:
        cur=db.execute("INSERT INTO notes(body,created_at) VALUES(?,?)",(body.body,time.time()))
        db.commit()
        return {"ok":True,"id":cur.lastrowid}

@router.get("/notes")
def list_notes(limit: int = 100, x_api_key: str | None = Header(default=None)):
    _auth(x_api_key); init_db()
    limit = max(1, min(limit, 500))
    with connect() as db:
        rows = db.execute("SELECT id,body,created_at FROM notes ORDER BY id DESC LIMIT ?", (limit,)).fetchall()
    return {"items": [dict(row) for row in rows]}

@router.get("/export.csv")
def export_csv(x_api_key: str | None = Header(default=None)):
    _auth(x_api_key); init_db()
    output=io.StringIO()
    writer=csv.writer(output); writer.writerow(["id","event_type","timestamp","category","payload"])
    with connect() as db:
        for row in db.execute("SELECT id,type,ts,category,payload FROM events ORDER BY id"):
            writer.writerow(list(row))
    output.seek(0)
    return StreamingResponse(iter([output.getvalue()]),media_type="text/csv; charset=utf-8",
      headers={"Content-Disposition":"attachment; filename=dualarin-live-events.csv"})

init_db()
