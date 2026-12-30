import tempfile
import unittest
from pathlib import Path

from core.event_bus import EventBus
from core.data_store import DataStore


class TestEventBus(unittest.TestCase):

    def test_publish_delivers_event(self):
        bus = EventBus()
        received = []
        bus.subscribe("task.created", received.append)

        result = bus.publish("task.created", "agent_0001", {"task_id": "task_001"})

        self.assertTrue(result["success"])
        self.assertEqual(result["delivered"], 1)
        self.assertEqual(received[0]["payload"]["task_id"], "task_001")

    def test_unsubscribe(self):
        bus = EventBus()
        received = []
        token = bus.subscribe("task.completed", received.append)

        self.assertTrue(bus.unsubscribe("task.completed", token))
        bus.publish("task.completed", "agent_0001")

        self.assertEqual(received, [])

    def test_wildcard_subscription(self):
        bus = EventBus()
        received = []
        bus.subscribe("*", received.append)

        bus.publish("team.created", "team_manager")

        self.assertEqual(len(received), 1)

    def test_database_persistence(self):
        with tempfile.TemporaryDirectory() as directory:
            store = DataStore(Path(directory) / "test.db")
            bus = EventBus(data_store=store)
            received = []
            bus.subscribe("task.created", received.append)

            result = bus.publish(
                "task.created",
                "agent_0001",
                {"task_id": "task_001"},
                correlation_id="corr_001",
                causation_id="cause_001",
            )

            events = store.read_events()
            self.assertTrue(result["success"])
            self.assertEqual(len(received), 1)
            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]["payload"]["task_id"], "task_001")
            self.assertEqual(events[0]["correlation_id"], "corr_001")
            self.assertEqual(events[0]["causation_id"], "cause_001")

    def test_database_failure_blocks_delivery(self):
        class FailingStore:
            def record_event(self, event):
                raise RuntimeError("storage failure")

        bus = EventBus(data_store=FailingStore())
        received = []
        bus.subscribe("task.created", received.append)

        with self.assertRaises(RuntimeError):
            bus.publish("task.created", "agent_0001")

        self.assertEqual(received, [])

    def test_database_read_events(self):
        with tempfile.TemporaryDirectory() as directory:
            store = DataStore(Path(directory) / "test.db")
            bus = EventBus(data_store=store)

            bus.publish("task.created", "agent_0001", {"id": "db_123"})
            events = bus.read_events()

            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]["payload"]["id"], "db_123")

    def test_event_persistence(self):
        with tempfile.TemporaryDirectory() as directory:
            log_file = Path(directory) / "events.jsonl"
            bus = EventBus(log_file)
            bus.publish("task.created", "agent_0001", {"id": "123"})

            events = bus.read_events()

            self.assertEqual(len(events), 1)
            self.assertEqual(events[0]["payload"]["id"], "123")


if __name__ == "__main__":
    unittest.main()
