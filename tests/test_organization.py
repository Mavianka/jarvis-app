import tempfile
import unittest
from pathlib import Path

from core.data_store import DataStore
from core.event_bus import EventBus
from core.organization import OrganizationCore


class TestOrganizationCore(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.store = DataStore(Path(self.temp.name) / "test.db")
        self.bus = EventBus(data_store=self.store)
        self.org = OrganizationCore(self.store, self.bus)

    def tearDown(self):
        self.temp.cleanup()

    def test_message_persistence(self):
        message_id = self.org.send_message(
            "agent_a", "Merhaba", recipient="agent_b"
        )
        messages = self.org.read_messages("agent_b")
        self.assertEqual(messages[0]["id"], message_id)

    def test_team_and_member_creation(self):
        team_id = self.org.create_team("Arastirma", "Ortak calisma", "agent_a")
        self.assertTrue(
            self.org.add_team_member(team_id, "agent_b")
        )

    def test_research_session_creation(self):
        session_id = self.org.create_research_session(
            "Proje", "Ortak arastirma"
        )
        self.assertTrue(session_id.startswith("session_"))

    def test_shared_knowledge(self):
        knowledge_id = self.org.store_knowledge(
            "agent_a", "Python", "Test bilgisi",
            evidence=["kaynak"], confidence=0.9
        )
        results = self.org.search_knowledge("Python")
        self.assertEqual(results[0]["id"], knowledge_id)

    def test_conflict_resolution(self):
        conflict_id = self.org.record_conflict(
            "Konu", ["Gorus A", "Gorus B"]
        )
        self.assertTrue(
            self.org.resolve_conflict(conflict_id, "Kanita dayali sonuc")
        )

    def test_agent_evaluation(self):
        result = self.org.evaluate_agent(
            "agent_a", {"accuracy": 90, "quality": 80}, "agent_b"
        )
        self.assertEqual(result["overall"], 85)

    def test_evolution_requires_approval(self):
        proposal = self.org.propose_evolution(
            "develop", "agent_a", "Performans gelistirme"
        )
        with self.assertRaises(PermissionError):
            self.org.approve_evolution(proposal)
        self.assertTrue(self.org.approve_evolution(proposal, approved=True))

    def test_capability_requires_approval(self):
        capability = self.org.submit_capability(
            "Test", "Test yetenegi", "def run():\n    return True\n"
        )
        with self.assertRaises(PermissionError):
            self.org.approve_capability(capability)
        self.assertTrue(
            self.org.approve_capability(capability, approved=True)
        )

    def test_invalid_capability_code_rejected(self):
        with self.assertRaises(SyntaxError):
            self.org.submit_capability("Bad", "Hatali kod", "def broken(")

    def test_events_are_published(self):
        received = []
        self.bus.subscribe("team.created", received.append)
        self.org.create_team("Test", "Amac", "agent_a")
        self.assertEqual(len(received), 1)


if __name__ == "__main__":
    unittest.main()
