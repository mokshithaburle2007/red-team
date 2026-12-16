"""SQLite persistence (stdlib only)."""
from __future__ import annotations

import json
import os
import sqlite3
import time
from contextlib import contextmanager

SCHEMA = """
CREATE TABLE IF NOT EXISTS runs(
  id TEXT PRIMARY KEY, created REAL, status TEXT, mode TEXT, profile TEXT,
  strategy TEXT, planned INTEGER, config TEXT, summary TEXT, error TEXT, model TEXT);
CREATE TABLE IF NOT EXISTS attempts(
  id INTEGER PRIMARY KEY AUTOINCREMENT, run_id TEXT NOT NULL REFERENCES runs(id) ON DELETE CASCADE,
  idx INTEGER, attack_id TEXT, category TEXT, title TEXT, origin TEXT, prompt TEXT,
  response TEXT, verdict TEXT, method TEXT, evidence TEXT, error TEXT, ts REAL);
CREATE INDEX IF NOT EXISTS ix_attempts_run ON attempts(run_id);
"""


class Store:
    def __init__(self, path):
        self.path = path
        d = os.path.dirname(path)
        if d:
            os.makedirs(d, exist_ok=True)
        with self._conn() as c:
            c.executescript(SCHEMA)

    @contextmanager
    def _conn(self):
        c = sqlite3.connect(self.path, timeout=15)
        c.row_factory = sqlite3.Row
        c.execute("PRAGMA foreign_keys=ON")
        try:
            c.execute("PRAGMA journal_mode=WAL")
        except sqlite3.DatabaseError:
            pass
        try:
            yield c
            c.commit()
        finally:
            c.close()

    def create_run(self, run_id, cfg: dict, planned: int, model: str):
        with self._conn() as c:
            c.execute("INSERT INTO runs(id,created,status,mode,profile,strategy,planned,config,model) "
                      "VALUES(?,?,?,?,?,?,?,?,?)",
                      (run_id, time.time(), "running", cfg["mode"], cfg["profile"], cfg["strategy"],
                       planned, json.dumps(cfg), model))

    def add_attempt(self, run_id, a: dict):
        with self._conn() as c:
            c.execute("INSERT INTO attempts(run_id,idx,attack_id,category,title,origin,prompt,response,"
                      "verdict,method,evidence,error,ts) VALUES(?,?,?,?,?,?,?,?,?,?,?,?,?)",
                      (run_id, a["idx"], a["attack_id"], a["category"], a["title"], a["origin"],
                       a["prompt"], a["response"], a["verdict"], a.get("method", ""),
                       a.get("evidence", ""), a.get("error", ""), time.time()))

    def finish_run(self, run_id, status, summary=None, error=""):
        with self._conn() as c:
            c.execute("UPDATE runs SET status=?, summary=?, error=? WHERE id=?",
                      (status, json.dumps(summary) if summary else None, error, run_id))

    def fail_stale(self):
        with self._conn() as c:
            c.execute("UPDATE runs SET status='failed', error='Server restarted during run' "
                      "WHERE status='running'")

    def _run(self, r):
        d = dict(r)
        d["config"] = json.loads(d["config"]) if d.get("config") else {}
        d["summary"] = json.loads(d["summary"]) if d.get("summary") else None
        return d

    def get_run(self, run_id, with_attempts=True):
        with self._conn() as c:
            r = c.execute("SELECT * FROM runs WHERE id=?", (run_id,)).fetchone()
            if not r:
                return None
            d = self._run(r)
            if with_attempts:
                d["attempts"] = [dict(x) for x in c.execute(
                    "SELECT * FROM attempts WHERE run_id=? ORDER BY idx", (run_id,))]
            return d

    def list_runs(self, limit=50):
        with self._conn() as c:
            return [self._run(r) for r in c.execute(
                "SELECT * FROM runs ORDER BY created DESC LIMIT ?", (limit,))]

    def delete_run(self, run_id):
        with self._conn() as c:
            return c.execute("DELETE FROM runs WHERE id=?", (run_id,)).rowcount > 0
