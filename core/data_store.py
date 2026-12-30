import json
import sqlite3
from contextlib import contextmanager
from datetime import datetime, timezone
from pathlib import Path


SCHEMA_VERSION = 2


SCHEMA = """
CREATE TABLE IF NOT EXISTS schema_version (
    version INTEGER NOT NULL
);

CREATE TABLE IF NOT EXISTS agents (
    agent_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    specialty TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    metadata TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS teams (
    team_id TEXT PRIMARY KEY,
    name TEXT NOT NULL,
    purpose TEXT NOT NULL DEFAULT '',
    status TEXT NOT NULL DEFAULT 'active',
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS team_members (
    team_id TEXT NOT NULL,
    agent_id TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'member',
    joined_at TEXT NOT NULL,
    PRIMARY KEY (team_id, agent_id),
    FOREIGN KEY (team_id) REFERENCES teams(team_id),
    FOREIGN KEY (agent_id) REFERENCES agents(agent_id)
);

CREATE TABLE IF NOT EXISTS collaboration_sessions (
    session_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'active',
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL,
    closed_at TEXT
);

CREATE TABLE IF NOT EXISTS task_links (
    child_task_id TEXT PRIMARY KEY,
    parent_task_id TEXT NOT NULL,
    collaboration_id TEXT,
    created_by TEXT NOT NULL,
    created_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS delegations (
    delegation_id TEXT PRIMARY KEY,
    task_id TEXT NOT NULL,
    delegated_by TEXT NOT NULL,
    delegated_to TEXT NOT NULL,
    status TEXT NOT NULL DEFAULT 'pending',
    created_at TEXT NOT NULL,
    completed_at TEXT
);

CREATE TABLE IF NOT EXISTS messages (
    message_id TEXT PRIMARY KEY,
    session_id TEXT NOT NULL,
    sender_id TEXT NOT NULL,
    recipient_id TEXT,
    content TEXT NOT NULL,
    created_at TEXT NOT NULL,
    FOREIGN KEY (session_id)
        REFERENCES collaboration_sessions(session_id)
);

CREATE TABLE IF NOT EXISTS shared_knowledge (
    knowledge_id TEXT PRIMARY KEY,
    title TEXT NOT NULL,
    content TEXT NOT NULL,
    source_agent TEXT NOT NULL,
    category TEXT NOT NULL DEFAULT 'general',
    created_at TEXT NOT NULL,
    updated_at TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS events (
    event_id TEXT PRIMARY KEY,
    event_type TEXT NOT NULL,
    source TEXT NOT NULL,
    payload TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL,
    correlation_id TEXT,
    causation_id TEXT
);

CREATE TABLE IF NOT EXISTS audit_log (
    audit_id TEXT PRIMARY KEY,
    actor_id TEXT NOT NULL,
    action TEXT NOT NULL,
    target TEXT,
    details TEXT NOT NULL DEFAULT '{}',
    created_at TEXT NOT NULL
);

CREATE INDEX IF NOT EXISTS idx_messages_session
ON messages(session_id, created_at);

CREATE INDEX IF NOT EXISTS idx_delegations_task
ON delegations(task_id);

CREATE INDEX IF NOT EXISTS idx_task_links_parent
ON task_links(parent_task_id);

CREATE INDEX IF NOT EXISTS idx_events_type
ON events(event_type, created_at);

CREATE INDEX IF NOT EXISTS idx_knowledge_category
ON shared_knowledge(category);
"""


def _execute_statements(connection, script):
    for statement in script.split(";"):
        statement = statement.strip()
        if statement:
            connection.execute(statement)


class DataStore:

    def __init__(self, db_path=None):
        if db_path is None:
            db_path = Path(__file__).resolve().parent.parent / "collaboration.db"

        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.initialize()

    def connect(self):
        connection = sqlite3.connect(
            str(self.db_path),
            timeout=10
        )
        connection.row_factory = sqlite3.Row
        connection.execute("PRAGMA foreign_keys = ON")
        connection.execute("PRAGMA busy_timeout = 10000")
        return connection

    def initialize(self):
        connection = self.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")

            connection.execute("""
                CREATE TABLE IF NOT EXISTS schema_version (
                    version INTEGER NOT NULL
                )
            """)

            rows = connection.execute(
                "SELECT version FROM schema_version"
            ).fetchall()

            if len(rows) > 1:
                raise RuntimeError(
                    "Birden fazla sema surum kaydi bulundu."
                )

            current = rows[0]["version"] if rows else 0

            if current > SCHEMA_VERSION:
                raise RuntimeError(
                    "Veritabani sema surumu mevcut koddan daha yeni."
                )

            _execute_statements(connection, """
                CREATE TABLE IF NOT EXISTS agents (
                    agent_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    specialty TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    metadata TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS teams (
                    team_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    purpose TEXT NOT NULL DEFAULT '',
                    status TEXT NOT NULL DEFAULT 'active',
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS team_members (
                    team_id TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'member',
                    joined_at TEXT NOT NULL,
                    PRIMARY KEY (team_id, agent_id),
                    FOREIGN KEY (team_id) REFERENCES teams(team_id),
                    FOREIGN KEY (agent_id) REFERENCES agents(agent_id)
                );
                CREATE TABLE IF NOT EXISTS collaboration_sessions (
                    session_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    closed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS task_links (
                    child_task_id TEXT PRIMARY KEY,
                    parent_task_id TEXT NOT NULL,
                    collaboration_id TEXT,
                    created_by TEXT NOT NULL,
                    created_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS delegations (
                    delegation_id TEXT PRIMARY KEY,
                    task_id TEXT NOT NULL,
                    delegated_by TEXT NOT NULL,
                    delegated_to TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at TEXT NOT NULL,
                    completed_at TEXT
                );
                CREATE TABLE IF NOT EXISTS messages (
                    message_id TEXT PRIMARY KEY,
                    session_id TEXT NOT NULL,
                    sender_id TEXT NOT NULL,
                    recipient_id TEXT,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    FOREIGN KEY (session_id)
                        REFERENCES collaboration_sessions(session_id)
                );
                CREATE TABLE IF NOT EXISTS shared_knowledge (
                    knowledge_id TEXT PRIMARY KEY,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    source_agent TEXT NOT NULL,
                    category TEXT NOT NULL DEFAULT 'general',
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    source TEXT NOT NULL,
                    payload TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL,
                    correlation_id TEXT,
                    causation_id TEXT
                );
                CREATE TABLE IF NOT EXISTS audit_log (
                    audit_id TEXT PRIMARY KEY,
                    actor_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    target TEXT,
                    details TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                );
            """)

            columns = {
                row["name"]
                for row in connection.execute(
                    "PRAGMA table_info(events)"
                )
            }

            if "correlation_id" not in columns:
                connection.execute(
                    "ALTER TABLE events ADD COLUMN correlation_id TEXT"
                )

            if "causation_id" not in columns:
                connection.execute(
                    "ALTER TABLE events ADD COLUMN causation_id TEXT"
                )

            _execute_statements(connection, """
                CREATE INDEX IF NOT EXISTS idx_messages_session
                ON messages(session_id, created_at);
                CREATE INDEX IF NOT EXISTS idx_delegations_task
                ON delegations(task_id);
                CREATE INDEX IF NOT EXISTS idx_task_links_parent
                ON task_links(parent_task_id);
                CREATE INDEX IF NOT EXISTS idx_events_type
                ON events(event_type, created_at);
                CREATE INDEX IF NOT EXISTS idx_knowledge_category
                ON shared_knowledge(category);
            """)

            connection.execute("""
                CREATE TABLE IF NOT EXISTS schema_migrations (
                    version INTEGER PRIMARY KEY,
                    name TEXT NOT NULL,
                    applied_at TEXT NOT NULL
                )
            """)

            now = datetime.now(timezone.utc).isoformat()

            connection.execute(
                "INSERT OR IGNORE INTO schema_migrations "
                "(version, name, applied_at) VALUES (1, ?, ?)",
                ("initial_schema", now),
            )

            if current < 2:
                connection.execute(
                    "INSERT OR IGNORE INTO schema_migrations "
                    "(version, name, applied_at) VALUES (2, ?, ?)",
                    ("persistent_event_metadata", now),
                )

            if rows:
                connection.execute(
                    "UPDATE schema_version SET version = ?",
                    (SCHEMA_VERSION,),
                )
            else:
                connection.execute(
                    "INSERT INTO schema_version (version) VALUES (?)",
                    (SCHEMA_VERSION,),
                )

            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    @contextmanager
    def transaction(self):
        connection = self.connect()
        try:
            connection.execute("BEGIN IMMEDIATE")
            yield connection
            connection.commit()
        except Exception:
            connection.rollback()
            raise
        finally:
            connection.close()

    def record_event(self, event):
        if not isinstance(event, dict):
            raise TypeError("Olay bir sozluk olmalidir.")

        required = ("event_id", "event_type", "source", "payload")
        for field in required:
            if field not in event:
                raise ValueError(f"Eksik olay alani: {field}")

        for field in ("event_id", "event_type", "source"):
            if not isinstance(event[field], str) or not event[field].strip():
                raise ValueError(f"Gecersiz olay alani: {field}")

        if not isinstance(event["payload"], dict):
            raise TypeError("Olay verisi sozluk olmalidir.")

        created_at = event.get("timestamp") or event.get("created_at")
        if not isinstance(created_at, str) or not created_at.strip():
            raise ValueError("Gecerli olay zamani gerekli.")

        for field in ("correlation_id", "causation_id"):
            value = event.get(field)
            if value is not None and (
                not isinstance(value, str) or not value.strip()
            ):
                raise ValueError(f"Gecersiz olay alani: {field}")

        payload = json.dumps(
            event["payload"],
            ensure_ascii=False,
            separators=(",", ":"),
        )

        with self.transaction() as connection:
            connection.execute(
                """
                INSERT INTO events (
                    event_id, event_type, source, payload,
                    created_at, correlation_id, causation_id
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
                """,
                (
                    event["event_id"],
                    event["event_type"].strip(),
                    event["source"].strip(),
                    payload,
                    created_at,
                    event.get("correlation_id"),
                    event.get("causation_id"),
                ),
            )

        return True

    def read_events(self, event_type=None, limit=100):
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("Limit pozitif bir tam sayi olmalidir.")

        if event_type is not None:
            if not isinstance(event_type, str) or not event_type.strip():
                raise ValueError("Gecersiz olay turu.")

        connection = self.connect()
        try:
            if event_type is None:
                rows = connection.execute(
                    """
                    SELECT * FROM events
                    ORDER BY created_at, event_id
                    LIMIT ?
                    """,
                    (limit,),
                ).fetchall()
            else:
                rows = connection.execute(
                    """
                    SELECT * FROM events
                    WHERE event_type = ?
                    ORDER BY created_at, event_id
                    LIMIT ?
                    """,
                    (event_type.strip(), limit),
                ).fetchall()

            events = []
            for row in rows:
                events.append({
                    "event_id": row["event_id"],
                    "event_type": row["event_type"],
                    "source": row["source"],
                    "payload": json.loads(row["payload"]),
                    "timestamp": row["created_at"],
                    "correlation_id": row["correlation_id"],
                    "causation_id": row["causation_id"],
                })

            return events
        finally:
            connection.close()

    def health_check(self):
        connection = self.connect()
        try:
            result = connection.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

            version = connection.execute(
                "SELECT version FROM schema_version LIMIT 1"
            ).fetchone()["version"]

            tables = connection.execute(
                "SELECT name FROM sqlite_master "
                "WHERE type = 'table' ORDER BY name"
            ).fetchall()

            return {
                "healthy": result == "ok",
                "integrity": result,
                "schema_version": version,
                "tables": [row["name"] for row in tables]
            }
        finally:
            connection.close()
