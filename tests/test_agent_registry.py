import json
import tempfile
import unittest
from pathlib import Path

from core.data_store import DataStore
from core.agent_registry import sync_registry


class TestAgentRegistry(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.root = Path(self.temp_dir.name)
        self.store = DataStore(self.root / "test.db")
        self.registry = self.root / "registry.json"

        data = {
            "agents": [
                {
                    "id": "agent_test",
                    "name": "Test Agent",
                    "specialty": "testing",
                    "instructions": "Test instructions",
                    "capabilities": ["analysis", "testing"],
                    "status": "active",
                    "created_at": "2026-12-30",
                    "version": "1.0"
                }
            ]
        }

        self.registry.write_text(
            json.dumps(data),
            encoding="utf-8"
        )

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_registry_import(self):
        result = sync_registry(self.registry, self.store)

        self.assertTrue(result["success"])
        self.assertEqual(result["count"], 1)

        connection = self.store.connect()
        try:
            row = connection.execute(
                "SELECT * FROM agents WHERE agent_id = ?",
                ("agent_test",)
            ).fetchone()
        finally:
            connection.close()

        self.assertEqual(row["name"], "Test Agent")
        metadata = json.loads(row["metadata"])
        self.assertEqual(metadata["instructions"], "Test instructions")
        self.assertEqual(metadata["capabilities"], ["analysis", "testing"])

    def test_repeated_import_is_idempotent(self):
        sync_registry(self.registry, self.store)
        sync_registry(self.registry, self.store)

        connection = self.store.connect()
        try:
            count = connection.execute(
                "SELECT COUNT(*) FROM agents"
            ).fetchone()[0]
        finally:
            connection.close()

        self.assertEqual(count, 1)

    def test_duplicate_ids_are_rejected(self):
        data = json.loads(self.registry.read_text(encoding="utf-8"))
        data["agents"].append(data["agents"][0])

        self.registry.write_text(
            json.dumps(data),
            encoding="utf-8"
        )

        with self.assertRaises(ValueError):
            sync_registry(self.registry, self.store)

        connection = self.store.connect()
        try:
            count = connection.execute(
                "SELECT COUNT(*) FROM agents"
            ).fetchone()[0]
        finally:
            connection.close()

        self.assertEqual(count, 0)


if __name__ == "__main__":
    unittest.main()
