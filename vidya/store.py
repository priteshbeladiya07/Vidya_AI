"""SQLite persistence for learner workspaces and replay-safe operations."""
import contextlib
import hashlib
import json
import sqlite3
import threading
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS workspace (
    id TEXT PRIMARY KEY, prefs TEXT NOT NULL DEFAULT '{}'
);
CREATE TABLE IF NOT EXISTS account (
    workspace TEXT PRIMARY KEY REFERENCES workspace(id) ON DELETE CASCADE,
    email TEXT UNIQUE NOT NULL, name TEXT NOT NULL, password_hash TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS login_session (
    token_hash TEXT PRIMARY KEY, workspace TEXT NOT NULL REFERENCES account(workspace) ON DELETE CASCADE,
    expires INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS login_expiry ON login_session(expires);
CREATE TABLE IF NOT EXISTS document (
    workspace TEXT NOT NULL REFERENCES workspace(id) ON DELETE CASCADE,
    id TEXT NOT NULL, hash TEXT NOT NULL, title TEXT NOT NULL, pages TEXT NOT NULL,
    topics TEXT NOT NULL DEFAULT '[]', created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
    PRIMARY KEY(workspace, id), UNIQUE(workspace, hash)
);
CREATE TABLE IF NOT EXISTS scan (
    workspace TEXT, doc TEXT, page INTEGER, bytes BLOB NOT NULL,
    PRIMARY KEY(workspace, doc, page),
    FOREIGN KEY(workspace, doc) REFERENCES document(workspace, id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS question (
    workspace TEXT, doc TEXT, id TEXT, topic TEXT NOT NULL, body TEXT NOT NULL,
    hints INTEGER NOT NULL DEFAULT 0, PRIMARY KEY(workspace, doc, id),
    FOREIGN KEY(workspace, doc) REFERENCES document(workspace, id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS operation (
    workspace TEXT, doc TEXT, id TEXT, kind TEXT NOT NULL, input TEXT NOT NULL, output TEXT,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, PRIMARY KEY(workspace, doc, id),
    FOREIGN KEY(workspace, doc) REFERENCES document(workspace, id) ON DELETE CASCADE
);
CREATE TABLE IF NOT EXISTS attempt (
    workspace TEXT, doc TEXT, question TEXT, topic TEXT NOT NULL,
    result TEXT NOT NULL, created TEXT NOT NULL,
    PRIMARY KEY(workspace, doc, question),
    FOREIGN KEY(workspace, doc, question) REFERENCES question(workspace, doc, id) ON DELETE CASCADE
);
CREATE INDEX IF NOT EXISTS attempt_topic ON attempt(workspace, doc, topic, created);
CREATE TABLE IF NOT EXISTS usage (
    id INTEGER PRIMARY KEY, workspace TEXT NOT NULL, provider TEXT NOT NULL,
    created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP, reserved REAL NOT NULL,
    input_tokens INTEGER, output_tokens INTEGER, outcome TEXT
);
CREATE INDEX IF NOT EXISTS usage_date ON usage(created);
CREATE INDEX IF NOT EXISTS usage_workspace ON usage(workspace, created);
"""


def encode(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def workspace_id(secret):
    return hashlib.sha256(secret.encode()).hexdigest()


class Store:
    def __init__(self, path):
        self.path = Path(path)
        self.path.parent.mkdir(exist_ok=True, parents=True)
        self.locks = [threading.Lock() for _ in range(32)]
        with self.connect() as db:
            db.execute("PRAGMA journal_mode=WAL")
            db.executescript(SCHEMA)

    @contextlib.contextmanager
    def connect(self):
        db = sqlite3.connect(self.path, timeout=10)
        db.row_factory = sqlite3.Row
        db.execute("PRAGMA foreign_keys=ON")
        db.execute("PRAGMA secure_delete=ON")
        try:
            with db:
                yield db
        finally:
            db.close()

    def lock(self, workspace):
        return self.locks[int(workspace[:8], 16) % len(self.locks)]

    def document(self, workspace, doc):
        with self.connect() as db:
            row = db.execute("SELECT * FROM document WHERE workspace=? AND id=?", (workspace, doc)).fetchone()
        if row:
            return {**dict(row), "pages": json.loads(row["pages"]), "topics": json.loads(row["topics"])}

    def attempts(self, workspace, doc=None):
        where = "workspace=? AND doc=?" if doc else "workspace=?"
        args = (workspace, doc) if doc else (workspace,)
        with self.connect() as db:
            rows = db.execute("SELECT * FROM attempt WHERE " + where + " ORDER BY created, rowid", args).fetchall()
        return [{"doc": row["doc"], "question": row["question"], "topic": row["topic"], "date": row["created"],
                 **json.loads(row["result"])} for row in rows]
