import sqlite3
import tempfile
import unittest
from pathlib import Path

from core.data_store import DataStore


class TestDataStore(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        db_path = Path(self.temp_dir.name) / "test.db"
        self.store = DataStore(db_path)

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_database_initialization(self):
        result = self.store.health_check()

        self.assertTrue(result["healthy"])
        self.assertEqual(result["integrity"], "ok")
        self.assertEqual(result["schema_version"], 2)

        expected = {
            "agents", "teams", "team_members",
            "collaboration_sessions", "task_links",
            "delegations", "messages", "shared_knowledge",
            "events", "audit_log"
        }
        self.assertTrue(expected.issubset(set(result["tables"])))


    def test_migration_from_version_1(self):
        legacy_path = Path(self.temp_dir.name) / "legacy.db"

        connection = sqlite3.connect(legacy_path)
        try:
            connection.execute(
                "CREATE TABLE schema_version (version INTEGER NOT NULL)"
            )
            connection.execute(
                "INSERT INTO schema_version (version) VALUES (1)"
            )
            connection.execute("""
                CREATE TABLE events (
                    event_id TEXT PRIMARY KEY,
                    event_type TEXT NOT NULL,
                    source TEXT NOT NULL,
                    payload TEXT NOT NULL DEFAULT '{}',
                    created_at TEXT NOT NULL
                )
            """)
            connection.execute(
                "INSERT INTO events "
                "(event_id, event_type, source, payload, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                ("evt_legacy", "test.created", "test", '{"ok": true}', "2026-12-30"),
            )
            connection.commit()
        finally:
            connection.close()

        migrated = DataStore(legacy_path)
        connection = migrated.connect()
        try:
            version = connection.execute(
                "SELECT version FROM schema_version"
            ).fetchone()["version"]

            columns = {
                row["name"]
                for row in connection.execute("PRAGMA table_info(events)")
            }

            event = connection.execute(
                "SELECT * FROM events WHERE event_id = ?",
                ("evt_legacy",),
            ).fetchone()

            migrations = connection.execute(
                "SELECT version FROM schema_migrations ORDER BY version"
            ).fetchall()
        finally:
            connection.close()

        self.assertEqual(version, 2)
        self.assertIn("correlation_id", columns)
        self.assertIn("causation_id", columns)
        self.assertIsNotNone(event)
        self.assertEqual(event["payload"], '{"ok": true}')
        self.assertEqual([row["version"] for row in migrations], [1, 2])


    def test_persistent_event_roundtrip(self):
        event = {
            "event_id": "evt_test_001",
            "event_type": "task.created",
            "source": "agent_test",
            "payload": {"task_id": "task_001", "value": 42},
            "timestamp": "2026-12-30T00:00:00+00:00",
            "correlation_id": "corr_001",
            "causation_id": "cause_001",
        }

        self.assertTrue(self.store.record_event(event))

        events = self.store.read_events()
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["event_id"], event["event_id"])
        self.assertEqual(events[0]["payload"], event["payload"])
        self.assertEqual(events[0]["correlation_id"], "corr_001")
        self.assertEqual(events[0]["causation_id"], "cause_001")

    def test_event_type_filter_and_limit(self):
        for index in range(3):
            self.store.record_event({
                "event_id": f"evt_filter_{index}",
                "event_type": "task.created" if index < 2 else "task.completed",
                "source": "test",
                "payload": {"index": index},
                "timestamp": f"2026-12-30T00:00:0{index}+00:00",
            })

        events = self.store.read_events(event_type="task.created", limit=1)
        self.assertEqual(len(events), 1)
        self.assertEqual(events[0]["event_type"], "task.created")

    def test_duplicate_event_id_rejected(self):
        event = {
            "event_id": "evt_duplicate",
            "event_type": "test.event",
            "source": "test",
            "payload": {},
            "timestamp": "2026-12-30T00:00:00+00:00",
        }

        self.store.record_event(event)

        with self.assertRaises(sqlite3.IntegrityError):
            self.store.record_event(event)

        self.assertEqual(len(self.store.read_events()), 1)

    def test_invalid_event_limit_rejected(self):
        for invalid_limit in (0, -1, True, "10"):
            with self.subTest(limit=invalid_limit):
                with self.assertRaises(ValueError):
                    self.store.read_events(limit=invalid_limit)

    def test_transaction_commit(self):
        with self.store.transaction() as connection:
            connection.execute(
                "INSERT INTO agents "
                "(agent_id, name, specialty, created_at) "
                "VALUES (?, ?, ?, ?)",
                ("agent_test", "Test Agent", "testing", "2026-12-30")
            )

        connection = self.store.connect()
        try:
            row = connection.execute(
                "SELECT name FROM agents WHERE agent_id = ?",
                ("agent_test",)
            ).fetchone()
        finally:
            connection.close()

        self.assertEqual(row["name"], "Test Agent")

    def test_transaction_rollback(self):
        with self.assertRaises(RuntimeError):
            with self.store.transaction() as connection:
                connection.execute(
                    "INSERT INTO agents "
                    "(agent_id, name, specialty, created_at) "
                    "VALUES (?, ?, ?, ?)",
                    ("agent_rollback", "Rollback", "testing", "2026-12-30")
                )
                raise RuntimeError("Test rollback")

        connection = self.store.connect()
        try:
            row = connection.execute(
                "SELECT agent_id FROM agents WHERE agent_id = ?",
                ("agent_rollback",)
            ).fetchone()
        finally:
            connection.close()

        self.assertIsNone(row)


if __name__ == "__main__":
    unittest.main()
