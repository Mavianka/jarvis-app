import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from core.system import JARVISCore


class TestJARVISCore(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        root = Path(self.temp.name)

        self.system = JARVISCore(
            db_path=root / "jarvis_test.db",
            registry_path=root / "registry.json",
        )

    def tearDown(self):
        self.temp.cleanup()

    def test_core_components_are_connected(self):
        self.assertIs(self.system.network.store, self.system.store)
        self.assertIs(self.system.network.events, self.system.events)
        self.assertIs(self.system.lifecycle.network, self.system.network)
        self.assertIs(self.system.organization.events, self.system.events)

    def test_task_execution_uses_central_lifecycle(self):
        with patch(
            "agent_executor.execute_task",
            return_value={"success": True},
        ) as executor:
            result = self.system.execute_task("task-1")

        self.assertTrue(result["success"])
        executor.assert_called_once_with(
            "task-1",
            provider="gemini",
            model=None,
            lifecycle=self.system.lifecycle,
            model_manager=self.system.models,
        )


if __name__ == "__main__":
    unittest.main()
