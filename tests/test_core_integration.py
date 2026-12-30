"""JARVISCore bütünleşik modül ve sağlık kontrolü testleri."""

import pathlib
import tempfile
import unittest

from core.system import JARVISCore


class TestJARVISCoreIntegration(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp_path = pathlib.Path(self._tmp.name)
        self.db_path = str(tmp_path / "test_collab.db")
        self.registry_path = str(tmp_path / "registry.json")
        self.core = JARVISCore(
            db_path=self.db_path,
            registry_path=self.registry_path,
        )

    def tearDown(self):
        try:
            self.core.stop_ecosystem()
        except Exception:
            pass
        self._tmp.cleanup()

    def test_all_core_subsystems_wired(self):
        for attr in (
            "store",
            "events",
            "network",
            "lifecycle",
            "organization",
            "substrate",
            "mycelium",
            "worker",
            "ecosystem",
            "memory",
            "clusters",
            "agent_lab",
            "evolution",
            "capabilities",
            "models",
            "orchestrator",
        ):
            self.assertTrue(hasattr(self.core, attr), f"Eksik bileşen: {attr}")
        self.assertIs(self.core.mycelium, self.core.substrate)

    def test_datastore_health_and_read_apis(self):
        health = self.core.store.health_check()
        self.assertIsNotNone(health)
        self.assertIsInstance(self.core.network.list_agents(), list)
        self.assertIsInstance(self.core.lifecycle.list_states(), (list, dict))
        self.assertIsInstance(self.core.clusters.list_active(), (list, dict))
        self.assertIsInstance(self.core.agent_lab.list_projects(), (list, dict))
        self.assertIsInstance(self.core.evolution.pending_proposals(), (list, dict))
        self.assertIsNotNone(self.core.evolution.statistics())
        self.assertIsNotNone(self.core.ecosystem_status())
        self.assertIsNotNone(self.core.model_status())


if __name__ == "__main__":
    unittest.main()
