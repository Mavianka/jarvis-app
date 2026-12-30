import unittest
from unittest.mock import patch

from core.task_orchestrator import TaskOrchestrator


class FakeLifecycle:
    def get_state(self, agent_id):
        return {"agent_id": agent_id, "state": "active"}


class FakeStore:
    pass


class FakeNetwork:
    pass


class TestTaskOrchestrator(unittest.TestCase):
    def setUp(self):
        self.orchestrator = TaskOrchestrator(
            FakeNetwork(), FakeLifecycle(), FakeStore()
        )
        self.parent = {
            "id": "parent-1",
            "title": "Ana araştırma",
            "status": "assigned",
            "assigned_agent": "agent-1",
        }
        self.specifications = [{
            "title": "Kaynak araştırması",
            "description": "Kaynakları incele",
            "specialty": "araştırma",
        }]

    def test_rejects_empty_plan(self):
        result = self.orchestrator.run("parent-1", [])
        self.assertFalse(result["success"])

    def test_rejects_invalid_subtask(self):
        result = self.orchestrator.run("parent-1", [{"title": "Eksik"}])
        self.assertFalse(result["success"])

    def test_parent_must_exist(self):
        with patch(
            "core.task_orchestrator.get_task", return_value=None
        ):
            result = self.orchestrator.run(
                "missing", self.specifications
            )
        self.assertFalse(result["success"])

    def test_successful_orchestration(self):
        with (
            patch("core.task_orchestrator.get_task", return_value=self.parent),
            patch("core.task_orchestrator.get_agent", return_value={
                "id": "agent-1", "status": "active"
            }),
            patch("core.task_orchestrator.update_task_status", return_value=True),
            patch("core.task_orchestrator.create_subtask", return_value={
                "success": True, "task": {"id": "child-1"}
            }),
            patch("core.task_orchestrator.execute_task", return_value={
                "success": True,
                "result": "Araştırma tamamlandı.",
                "agent": "Araştırma ajanı",
            }),
            patch("core.task_orchestrator.complete_task", return_value=True) as complete,
        ):
            result = self.orchestrator.run(
                "parent-1", self.specifications
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["completed_count"], 1)
        complete.assert_called_once()

    def test_failed_child_fails_parent(self):
        with (
            patch("core.task_orchestrator.get_task", return_value=self.parent),
            patch("core.task_orchestrator.get_agent", return_value={
                "id": "agent-1", "status": "active"
            }),
            patch("core.task_orchestrator.update_task_status", return_value=True) as update,
            patch("core.task_orchestrator.create_subtask", return_value={
                "success": True, "task": {"id": "child-1"}
            }),
            patch("core.task_orchestrator.execute_task", return_value={
                "success": False, "message": "Ajan başarısız."
            }),
        ):
            result = self.orchestrator.run(
                "parent-1", self.specifications
            )

        self.assertFalse(result["success"])
        update.assert_any_call("parent-1", "failed")

    def test_inactive_parent_agent_is_rejected(self):
        with (
            patch("core.task_orchestrator.get_task", return_value=self.parent),
            patch("core.task_orchestrator.get_agent", return_value={
                "id": "agent-1", "status": "active"
            }),
            patch.object(
                self.orchestrator.lifecycle,
                "get_state",
                return_value={"state": "paused"},
            ),
        ):
            result = self.orchestrator.run(
                "parent-1", self.specifications
            )

        self.assertFalse(result["success"])
        self.assertIn("yaşam döngüsü", result["message"])


if __name__ == "__main__":
    unittest.main()
