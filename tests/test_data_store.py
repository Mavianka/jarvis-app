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
        self.assertEqual(result["schema_version"], 1)

        expected = {
            "agents", "teams", "team_members",
            "collaboration_sessions", "task_links",
            "delegations", "messages", "shared_knowledge",
            "events", "audit_log"
        }
        self.assertTrue(expected.issubset(set(result["tables"])))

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
