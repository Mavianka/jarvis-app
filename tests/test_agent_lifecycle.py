import tempfile
import unittest
from pathlib import Path

from core.data_store import DataStore
from core.event_bus import EventBus
from core.agent_network import AgentNetwork
from core.agent_lifecycle import AgentLifecycle


class TestAgentLifecycle(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)
        self.store = DataStore(root / "test.db")
        self.bus = EventBus(data_store=self.store)
        self.network = AgentNetwork(
            self.store, self.bus, root / "registry.json"
        )
        self.agent = self.network.register_agent(
            "Test Ajan", "Test", "Test talimatı", []
        )
        self.lifecycle = AgentLifecycle(
            self.network, self.store, self.bus
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_initial_state(self):
        state = self.lifecycle.get_state(self.agent["id"])
        self.assertEqual(state["state"], "active")

    def test_approval_required(self):
        with self.assertRaises(PermissionError):
            self.lifecycle.pause(self.agent["id"], "Bakım")

    def test_pause_and_resume(self):
        self.assertTrue(
            self.lifecycle.pause(
                self.agent["id"], "Bakım", approved=True
            )
        )
        self.assertEqual(
            self.lifecycle.get_state(self.agent["id"])["state"],
            "paused",
        )
        self.assertEqual(
            self.network.get_agent(self.agent["id"])["status"],
            "inactive",
        )
        self.assertTrue(
            self.lifecycle.resume(
                self.agent["id"], "Bakım tamamlandı", approved=True
            )
        )
        self.assertEqual(
            self.lifecycle.get_state(self.agent["id"])["state"],
            "active",
        )

    def test_retired_agent_cannot_resume(self):
        self.assertTrue(
            self.lifecycle.retire(
                self.agent["id"], "Görev sona erdi", approved=True
            )
        )
        with self.assertRaises(ValueError):
            self.lifecycle.resume(
                self.agent["id"], "Yeniden başlat", approved=True
            )

    def test_invalid_transition_rejected(self):
        with self.assertRaises(ValueError):
            self.lifecycle.transition(
                self.agent["id"], "unknown", "Test", approved=True
            )

    def test_unknown_agent_rejected(self):
        with self.assertRaises(ValueError):
            self.lifecycle.pause(
                "unknown_agent", "Test", approved=True
            )


if __name__ == "__main__":
    unittest.main()
