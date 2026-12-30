import unittest
from unittest.mock import patch, Mock

from core.task_orchestrator import TaskOrchestrator


class Lifecycle:
    def get_state(self, agent_id):
        return {"agent_id": agent_id, "state": "active"}


class Organization:
    def __init__(self):
        self.members = []
        self.messages = []
        self.knowledge = []

    def create_team(self, name, purpose, creator):
        return "team-1"

    def add_team_member(self, team_id, agent_id, role="member"):
        self.members.append((team_id, agent_id, role))
        return True

    def create_research_session(self, title, purpose, team_id=None):
        return "session-1"

    def send_message(self, **kwargs):
        self.messages.append(kwargs)
        return "message-1"

    def store_knowledge(self, **kwargs):
        self.knowledge.append(kwargs)
        if not isinstance(kwargs.get("evidence"), list):
            raise TypeError("evidence liste olmalidir.")
        return "knowledge-1"


class Network:
    def __init__(self, agents):
        self.agents = agents
        self.organization = Organization()

    def list_agents(self):
        return self.agents


class DynamicOrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.parent = {
            "id": "parent-1",
            "title": "Ana araştırma",
            "status": "assigned",
            "assigned_agent": "owner-1",
        }
        self.agents = [
            {"id": "owner-1", "name": "Koordinatör",
             "specialty": "yönetim", "status": "active"},
            {"id": "expert-1", "name": "Uzman",
             "specialty": "araştırma", "status": "active"},
            {"id": "paused-1", "name": "Pasif uzman",
             "specialty": "araştırma", "status": "paused"},
        ]
        self.network = Network(self.agents)
        self.orchestrator = TaskOrchestrator(
            self.network, Lifecycle(), Mock()
        )
        self.plan = [{
            "title": "Kaynak araştırması",
            "description": "Kaynakları incele",
            "specialty": "araştırma",
        }]

    def _patches(self):
        return (
            patch("core.task_orchestrator.get_task",
                  return_value=self.parent),
            patch("core.task_orchestrator.get_agent",
                  return_value={"id": "owner-1", "status": "active"}),
            patch("core.task_orchestrator.update_task_status",
                  return_value=True),
            patch("core.task_orchestrator.create_subtask",
                  return_value={"success": True,
                                "task": {"id": "child-1"}}),
            patch("core.task_orchestrator.assign_task",
                  return_value={"success": True}),
            patch("core.task_orchestrator.execute_task",
                  return_value={"success": True,
                                "result": "Araştırma tamamlandı.",
                                "agent": "Uzman"}),
            patch("core.task_orchestrator.complete_task",
                  return_value=True),
        )

    def test_dynamic_team_assignment_and_knowledge(self):
        with self._patches()[0] as parent, \
             self._patches()[1], \
             self._patches()[2], \
             self._patches()[3], \
             self._patches()[4] as assign, \
             self._patches()[5] as execute, \
             self._patches()[6]:
            result = self.orchestrator.run("parent-1", self.plan)

        self.assertTrue(result["success"], result)
        self.assertEqual(result["team_id"], "team-1")
        self.assertEqual(result["session_id"], "session-1")
        self.assertEqual(result["results"][0]["agent_id"], "expert-1")
        assign.assert_called_once_with("child-1", "expert-1")
        execute.assert_called_once()
        self.assertIn(
            ("team-1", "expert-1", "specialist"),
            self.network.organization.members,
        )
        self.assertEqual(len(self.network.organization.messages), 2)
        self.assertEqual(len(self.network.organization.knowledge), 1)
        self.assertIsInstance(
            self.network.organization.knowledge[0]["evidence"], list
        )

    def test_paused_specialist_is_not_selected(self):
        self.network.agents = [
            agent for agent in self.agents
            if agent["id"] != "expert-1"
        ]
        with patch("core.task_orchestrator.get_task",
                   return_value=self.parent), \
             patch("core.task_orchestrator.get_agent",
                   return_value={"id": "owner-1", "status": "active"}):
            result = self.orchestrator.run("parent-1", self.plan)

        self.assertFalse(result["success"])
        self.assertEqual(result["stage"], "agent_selection")

    def test_no_specialist_fails_before_creating_team(self):
        self.network.agents = [self.agents[0]]
        with patch("core.task_orchestrator.get_task",
                   return_value=self.parent), \
             patch("core.task_orchestrator.get_agent",
                   return_value={"id": "owner-1", "status": "active"}):
            result = self.orchestrator.run("parent-1", self.plan)

        self.assertFalse(result["success"])
        self.assertIsNone(result.get("team_id"))
        self.assertEqual(result["stage"], "agent_selection")


if __name__ == "__main__":
    unittest.main()
