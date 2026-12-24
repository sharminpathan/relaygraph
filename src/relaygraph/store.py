"""SQLite persistence. JSON payloads only; never deserialize executable objects."""
from __future__ import annotations
import json
import sqlite3
import time
from pathlib import Path
from typing import Any

def encode(value: Any) -> str:
    return json.dumps(value, ensure_ascii=False, allow_nan=False, sort_keys=True)

def clone(value: Any) -> Any:
    return json.loads(encode(value))

class Store:
    def __init__(self, path: str | Path = ":memory:"):
        self.db = sqlite3.connect(str(path))
        self.db.execute("PRAGMA journal_mode=WAL")
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS runs (
            id TEXT PRIMARY KEY, signature TEXT NOT NULL, snapshot TEXT NOT NULL,
            revision INTEGER NOT NULL DEFAULT 0);
        CREATE TABLE IF NOT EXISTS events (
            seq INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL,
            at REAL NOT NULL, payload TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS memory (
            scope TEXT, key TEXT, value TEXT NOT NULL, PRIMARY KEY(scope,key));
        """)
    def create(self, run_id, signature, snapshot):
        with self.db:
            self.db.execute("INSERT INTO runs(id,signature,snapshot) VALUES(?,?,?)",
                            (run_id, signature, encode(snapshot)))
    def load(self, run_id):
        row = self.db.execute("SELECT signature,snapshot,revision FROM runs WHERE id=?",
                              (run_id,)).fetchone()
        if row is None:
            raise KeyError(f"Unknown run: {run_id}")
        return row[0], json.loads(row[1]), row[2]
    def save(self, run_id, snapshot, revision, events=()):
        """Commit state and corresponding events in a single transaction."""
        with self.db:
            cur = self.db.execute(
                "UPDATE runs SET snapshot=?,revision=revision+1 WHERE id=? AND revision=?",
                (encode(snapshot), run_id, revision))
            if cur.rowcount != 1:
                raise RuntimeError("Concurrent checkpoint update; stop this runner")
            self.db.executemany("INSERT INTO events(run_id,at,payload) VALUES(?,?,?)",
                                [(run_id, time.time(), encode(e)) for e in events])
        return revision + 1
    def event(self, run_id, payload):
        with self.db:
            self.db.execute("INSERT INTO events(run_id,at,payload) VALUES(?,?,?)",
                            (run_id, time.time(), encode(payload)))
    def events(self, run_id):
        return [dict(seq=s, at=t, **json.loads(p)) for s,t,p in self.db.execute(
            "SELECT seq,at,payload FROM events WHERE run_id=? ORDER BY seq", (run_id,))]
    def remember(self, scope, key, value):
        with self.db:
            self.db.execute("INSERT INTO memory VALUES(?,?,?) ON CONFLICT(scope,key) "
                            "DO UPDATE SET value=excluded.value", (scope, key, encode(value)))
    def recall(self, scope, key, default=None):
        row = self.db.execute("SELECT value FROM memory WHERE scope=? AND key=?",
                              (scope,key)).fetchone()
        return json.loads(row[0]) if row else default
    def search(self, scope, query, limit=10):
        if limit < 0:
            raise ValueError("limit must be nonnegative")
        tokens = set(query.casefold().split())
        ranked = []
        for key, value in self.db.execute("SELECT key,value FROM memory WHERE scope=?", (scope,)):
            hay = (key + " " + value).casefold()
            score = sum(token in hay for token in tokens)
            if score:
                ranked.append((score, key, json.loads(value)))
        return [{"key": k, "value": v, "score": s}
                for s,k,v in sorted(ranked, key=lambda x: (-x[0],x[1]))[:limit]]
    def close(self):
        self.db.close()
    def __enter__(self):
        return self
    def __exit__(self, *_):
        self.close()
