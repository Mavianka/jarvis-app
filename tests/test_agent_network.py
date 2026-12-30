import json
import tempfile
import unittest
from pathlib import Path

from core.data_store import DataStore
from core.event_bus import EventBus
from core.agent_network import AgentNetwork


class TestAgentNetwork(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.store = DataStore(root / "test.db")
        self.bus = EventBus(data_store=self.store)
        self.network = AgentNetwork(
            self.store,
            self.bus,
            registry_path=root / "registry.json",
        )

    def tearDown(self):
        self.temp.cleanup()

    def register(self, name="Arastirmaci"):
        return self.network.register_agent(
            name,
            "Arastirma",
            "Arastirma gorevlerini yerine getir.",
            ["analiz"],
        )

    def test_registration_and_database_sync(self):
        agent = self.register()
        self.assertIsNotNone(self.network.get_agent(agent["id"]))

        with self.store.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM agents WHERE agent_id = ?",
                (agent["id"],),
            ).fetchone()

        self.assertIsNotNone(row)
        self.assertEqual(row["name"], "Arastirmaci")

    def test_unregistered_agent_rejected(self):
        with self.assertRaises(ValueError):
            self.network.create_team(
                "Test", "Test ekibi", "olmayan_ajan"
            )

    def test_registered_agents_can_collaborate(self):
        first = self.register("Ajan Bir")
        second = self.register("Ajan Iki")

        team_id = self.network.create_team(
            "Arastirma", "Ortak calisma", first["id"]
        )
        self.assertTrue(
            self.network.add_team_member(team_id, second["id"])
        )

        message_id = self.network.send_message(
            first["id"],
            "Calismaya baslayalim.",
            recipient=second["id"],
        )
        self.assertTrue(message_id.startswith("msg_"))

    def test_direct_status_change_is_rejected(self):
        agent = self.register()
        with self.assertRaises(PermissionError):
            self.network.set_agent_status(agent["id"], "inactive")

        current = self.network.get_agent(agent["id"])
        self.assertEqual(current["status"], "active")

    def test_duplicate_agent_name_rejected(self):
        self.register()
        with self.assertRaises(ValueError):
            self.register()

    def test_invalid_status_rejected(self):
        agent = self.register()
        with self.assertRaises(ValueError):
            self.network.set_agent_status(agent["id"], "unknown")


if __name__ == "__main__":
    unittest.main()
