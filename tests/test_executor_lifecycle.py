import unittest
from unittest.mock import patch

import agent_executor


class FakeLifecycle:
    def __init__(self, state):
        self.state = state

    def get_state(self, agent_id):
        return {"agent_id": agent_id, "state": self.state}


class TestExecutorLifecycle(unittest.TestCase):
    def setUp(self):
        self.task = {
            "id": "task-1",
            "status": "assigned",
            "assigned_agent": "agent-1",
            "title": "Test",
            "description": "Test görevi",
            "specialty": "Test",
        }
        self.agent = {
            "id": "agent-1",
            "name": "Test Ajan",
            "status": "active",
            "specialty": "Test",
        }

    def _run(self, state):
        with (
            patch.object(agent_executor, "get_task", return_value=self.task),
            patch.object(agent_executor, "get_agent", return_value=self.agent),
            patch.object(agent_executor, "generate_response") as generate,
        ):
            result = agent_executor.execute_task(
                "task-1",
                lifecycle=FakeLifecycle(state),
            )
            generate.assert_not_called()
            return result

    def test_paused_agent_cannot_execute(self):
        result = self._run("paused")
        self.assertFalse(result["success"])
        self.assertIn("yaşam döngüsü", result["message"])

    def test_retired_agent_cannot_execute(self):
        result = self._run("retired")
        self.assertFalse(result["success"])
        self.assertIn("yaşam döngüsü", result["message"])


if __name__ == "__main__":
    unittest.main()
