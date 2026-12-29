import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.data_store import DataStore
from core.task_coordinator import (
    create_subtask,
    request_delegation,
    resolve_delegation,
)


class TestTaskCoordinator(unittest.TestCase):

    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.store = DataStore(Path(self.temp_dir.name) / "test.db")

        self.source = {
            "id": "agent_source",
            "specialty": "matematik",
            "status": "active",
        }
        self.target = {
            "id": "agent_target",
            "specialty": "matematik",
            "status": "active",
        }
        self.parent = {
            "id": "task_parent",
            "specialty": "matematik",
            "assigned_agent": "agent_source",
            "status": "assigned",
        }

    def tearDown(self):
        self.temp_dir.cleanup()

    def agents(self, agent_id):
        return {
            "agent_source": self.source,
            "agent_target": self.target,
        }.get(agent_id)

    def insert_delegation(self, status="pending"):
        with self.store.transaction() as connection:
            connection.execute(
                """
                INSERT INTO delegations
                (delegation_id, task_id, delegated_by, delegated_to,
                 status, created_at)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                (
                    "delegation_test",
                    "task_test",
                    "agent_source",
                    "agent_target",
                    status,
                    "2026-12-30",
                ),
            )

    def test_create_subtask_and_link(self):
        child = {"id": "task_child"}
        with (
            patch("core.task_coordinator._active_agent", return_value=self.source),
            patch("core.task_coordinator.get_task", return_value=self.parent),
            patch(
                "core.task_coordinator.create_task",
                return_value={"success": True, "task": child},
            ),
        ):
            result = create_subtask(
                "task_parent",
                "Alt görev",
                "Açıklama",
                "matematik",
                "agent_source",
                self.store,
            )

        self.assertTrue(result["success"])
        connection = self.store.connect()
        try:
            row = connection.execute(
                "SELECT * FROM task_links WHERE child_task_id = ?",
                ("task_child",),
            ).fetchone()
        finally:
            connection.close()

        self.assertEqual(row["parent_task_id"], "task_parent")
        self.assertEqual(row["created_by"], "agent_source")

    def test_subtask_rejects_blank_input(self):
        result = create_subtask(
            "task_parent", " ", "Açıklama",
            "matematik", "agent_source", self.store,
        )
        self.assertFalse(result["success"])

    def test_subtask_rejects_non_owner(self):
        other = dict(self.parent, assigned_agent="agent_target")
        with (
            patch("core.task_coordinator._active_agent", return_value=self.source),
            patch("core.task_coordinator.get_task", return_value=other),
        ):
            result = create_subtask(
                "task_parent", "Alt görev", "Açıklama",
                "matematik", "agent_source", self.store,
            )

        self.assertFalse(result["success"])

    def test_delegation_request_created(self):
        with (
            patch("core.task_coordinator._active_agent", side_effect=self.agents),
            patch("core.task_coordinator.get_task", return_value=self.parent),
        ):
            result = request_delegation(
                "task_parent", "agent_source", "agent_target", self.store
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "pending")

    def test_self_delegation_rejected(self):
        with patch(
            "core.task_coordinator._active_agent",
            return_value=self.source,
        ):
            result = request_delegation(
                "task_parent", "agent_source", "agent_source", self.store
            )

        self.assertFalse(result["success"])

    def test_duplicate_pending_delegation_rejected(self):
        self.insert_delegation()
        with (
            patch("core.task_coordinator._active_agent", side_effect=self.agents),
            patch("core.task_coordinator.get_task", return_value=self.parent),
        ):
            result = request_delegation(
                "task_test", "agent_source", "agent_target", self.store
            )

        self.assertFalse(result["success"])

    def test_wrong_specialty_rejected(self):
        wrong_target = dict(self.target, specialty="fizik")
        with (
            patch(
                "core.task_coordinator._active_agent",
                side_effect=lambda agent_id: {
                    "agent_source": self.source,
                    "agent_target": wrong_target,
                }.get(agent_id),
            ),
            patch("core.task_coordinator.get_task", return_value=self.parent),
        ):
            result = request_delegation(
                "task_parent", "agent_source", "agent_target", self.store
            )

        self.assertFalse(result["success"])

    def test_delegation_accepted(self):
        self.insert_delegation()
        with (
            patch("core.task_coordinator._active_agent", return_value=self.target),
            patch(
                "core.task_coordinator.get_task",
                return_value=dict(
                    self.parent,
                    id="task_test",
                ),
            ),
            patch(
                "core.task_coordinator.assign_task",
                return_value={"success": True},
            ) as assign,
        ):
            result = resolve_delegation(
                "delegation_test", "agent_target", True, self.store
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "accepted")
        assign.assert_called_once_with("task_test", "agent_target")

    def test_delegation_declined(self):
        self.insert_delegation()
        with patch(
            "core.task_coordinator._active_agent",
            return_value=self.target,
        ):
            result = resolve_delegation(
                "delegation_test", "agent_target", False, self.store
            )

        self.assertTrue(result["success"])
        self.assertEqual(result["status"], "declined")

    def test_wrong_agent_cannot_resolve(self):
        self.insert_delegation()
        with patch(
            "core.task_coordinator._active_agent",
            return_value=self.source,
        ):
            result = resolve_delegation(
                "delegation_test", "agent_source", True, self.store
            )

        self.assertFalse(result["success"])

    def test_resolved_request_cannot_be_resolved_again(self):
        self.insert_delegation(status="accepted")
        with patch(
            "core.task_coordinator._active_agent",
            return_value=self.target,
        ):
            result = resolve_delegation(
                "delegation_test", "agent_target", False, self.store
            )

        self.assertFalse(result["success"])

    def test_invalid_accept_value_rejected(self):
        result = resolve_delegation(
            "delegation_test", "agent_target", "yes", self.store
        )
        self.assertFalse(result["success"])


if __name__ == "__main__":
    unittest.main()
