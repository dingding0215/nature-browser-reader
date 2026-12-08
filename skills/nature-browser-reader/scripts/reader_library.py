"""Local paper archive. Only explicitly opened local readers can register executable HTML."""
from contextlib import closing
import json
from pathlib import Path
import re
import sqlite3
import tempfile
import time

KEY = re.compile(r"[a-f0-9]{64}")
ITEM = re.compile(r"[a-zA-Z0-9_-]{1,180}")
KINDS = {"note", "highlight", "writing", "figure", "tags"}
DATA = re.compile(r'<script type="application/json" id="reader-data">(.*?)</script>', re.S)


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def identity(obj):
    if not isinstance(obj, dict):
        raise ValueError("invalid library record")
    k, kind, uid = (obj.get(x) for x in ("paperKey", "kind", "id"))
    if not all(isinstance(x, str) for x in (k, kind, uid)) or not KEY.fullmatch(k) or kind not in KINDS or not ITEM.fullmatch(uid):
        raise ValueError("invalid library key")
    return k, kind, uid


class Library:
    def __init__(self, root):
        self.root = Path(root).expanduser().resolve()
        self.root.mkdir(parents=True, exist_ok=True, mode=0o700)
        self.db = self.root / "library.sqlite3"
        with closing(sqlite3.connect(self.db)) as db:
            db.executescript("""
                CREATE TABLE IF NOT EXISTS papers (key TEXT PRIMARY KEY, info TEXT NOT NULL);
                CREATE TABLE IF NOT EXISTS items (
                    paper TEXT, kind TEXT, id TEXT, value TEXT, media TEXT,
                    updated INTEGER NOT NULL, PRIMARY KEY(paper,kind,id));
                CREATE INDEX IF NOT EXISTS by_kind ON items(kind,paper);
            """)

    def page(self, key):
        if not KEY.fullmatch(key):
            raise ValueError("invalid paper key")
        return self.root / "papers" / key / "reader.html"

    def register(self, reader):
        raw = Path(reader).read_bytes()
        match = DATA.search(raw.decode("utf-8"))
        if not match:
            raise ValueError("Missing paper metadata. Render this reader again.")
        data = json.loads(match[1])
        key = data.get("paperKey", "")
        dest = self.page(key)
        paper = data["paper"]
        info = {k: paper.get(k, "") for k in ("title", "title_zh", "authors", "year", "venue", "doi")}
        dest.parent.mkdir(parents=True, exist_ok=True)
        if not dest.exists() or dest.read_bytes() != raw:
            with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as tmp:
                tmp.write(raw)
            Path(tmp.name).replace(dest)
        with closing(sqlite3.connect(self.db)) as db, db:
            db.execute("INSERT OR REPLACE INTO papers VALUES (?,?)", (key, encode(info)))
        return key

    def request(self, payload):
        if not isinstance(payload, dict):
            raise ValueError("invalid library request")
        action = payload.get("action")
        with closing(sqlite3.connect(self.db, timeout=10)) as db, db:
            if action == "list":
                papers = [{"paperKey": k, "paper": json.loads(info), "open": self.page(k).is_file()}
                          for k, info in db.execute("SELECT key,info FROM papers")]
                # List views never load full images. Null records prevent an old browser
                # cache from restoring a deletion during automatic first import.
                items = [dict(paperKey=k, kind=t, id=i, value=json.loads(v) if v else None)
                         for k,t,i,v in db.execute("SELECT paper,kind,id,value FROM items ORDER BY updated DESC")]
                return dict(papers=papers, items=items)
            if action == "media":
                row = db.execute("SELECT media FROM items WHERE paper=? AND kind=? AND id=?",
                                 identity(payload)).fetchone()
                return {"media": json.loads(row[0]) if row and row[0] else None}
            if action not in ("merge", "edit") or not isinstance(payload.get("items"), list):
                raise ValueError("invalid library action")
            for p in payload.get("papers", []):
                if not isinstance(p, dict) or not isinstance(p.get("paperKey"), str) or not KEY.fullmatch(p["paperKey"]) or not isinstance(p.get("paper"), dict):
                    raise ValueError("invalid paper")
                db.execute("INSERT OR IGNORE INTO papers VALUES (?,?)", (p["paperKey"], encode(p["paper"])))
            count = 0
            for obj in payload["items"]:
                k,t,i = identity(obj)
                v = obj["value"] if "value" in obj else False
                if v is None and action == "edit":
                    value = media = None
                else:
                    if not isinstance(v, dict) or (t != "tags" and v.get("id") != i):
                        raise ValueError("invalid item")
                    if t in ("writing", "figure") and v.get("paperKey") != k:
                        raise ValueError("mismatched paper")
                    value = encode(v)
                    media = encode(obj.get("media")) if t == "figure" else None
                db.execute("INSERT OR IGNORE INTO papers VALUES (?,?)", (k, encode({"title": str((v or {}).get("paperTitle", ""))})))
                insert = "INSERT OR IGNORE" if action == "merge" else "INSERT OR REPLACE"
                count += db.execute(insert + " INTO items VALUES (?,?,?,?,?,?)",
                                    (k,t,i,value,media,time.time_ns())).rowcount
            return {"changed": count}
