"""Miselyum substratı, kolektif hafıza, evrim ve CLI köprüsü uçtan uca testleri."""

import contextlib
import io
import pathlib
import shutil
import tempfile
import unittest

from core.cli_bridge import handle_core_command
from core.system import JARVISCore


class TestMyceliumEndToEndFlow(unittest.TestCase):
    def setUp(self):
        self._tmp = tempfile.TemporaryDirectory()
        tmp = pathlib.Path(self._tmp.name)
        src_registry = pathlib.Path("agents/registry.json")
        dst_registry = tmp / "registry.json"
        if src_registry.exists():
            shutil.copy2(src_registry, dst_registry)
        self.core = JARVISCore(
            db_path=str(tmp / "collab.db"),
            registry_path=str(dst_registry),
        )
        agents = self.core.network.list_agents()
        self.assertGreater(len(agents), 0, "En az bir test ajanı gerekli.")
        self.agent_id = agents[0].get("agent_id") or agents[0].get("id")
        self.domain = agents[0].get("specialty") or "general"

    def tearDown(self):
        try:
            self.core.stop_ecosystem()
        except Exception:
            pass
        self._tmp.cleanup()

    def test_mycelium_signal_lifecycle(self):
        emitted = self.core.mycelium.emit(
            domain=self.domain,
            signal_type="task",
            payload={"description": "İzole miselyum testi"},
            emitted_by=self.agent_id,
        )
        sig_id = emitted["signal_id"] if isinstance(emitted, dict) else emitted

        discovered = self.core.mycelium.discover(self.agent_id, limit=10)
        self.assertTrue(discovered)

        claimed = self.core.mycelium.claim_next(self.agent_id, domains=[self.domain])
        self.assertIsNotNone(claimed)

        completed = self.core.mycelium.complete(
            sig_id, self.agent_id, result={"ok": True}
        )
        self.assertIsNotNone(completed)
        self.assertIsNotNone(self.core.mycelium.decay(factor=0.95))
        self.assertIsNotNone(self.core.mycelium.stats())

    def test_collective_memory_and_conflicts(self):
        mem = self.core.memory.store_memory(
            topic="termux_test_konu",
            content="İlk doğrulanan bulgu",
            source_agent=self.agent_id,
            domain=self.domain,
            confidence=0.6,
        )
        mem_id = mem["memory_id"] if isinstance(mem, dict) else mem.get("id") if hasattr(mem, "get") else mem
        results = self.core.memory.retrieve("doğrulanan bulgu", domain=self.domain)
        self.assertTrue(results)
        if mem_id:
            self.core.memory.reinforce(mem_id, amount=0.1)
        conflicts = self.core.memory.find_conflicts("termux_test_konu", domain=self.domain)
        self.assertIsNotNone(conflicts)
        self.assertIsNotNone(self.core.memory.statistics())

    def test_evolution_observe_propose_review(self):
        obs = self.core.evolution.observe(
            domain=self.domain,
            observation_type="task_quality",
            score=0.85,
            details={"note": "İyi performans"},
            agent_id=self.agent_id,
        )
        self.assertIsNotNone(obs)
        prop = self.core.evolution.propose(
            proposal_type="strengthen_path",
            target=self.agent_id,
            reason="Test amaçlı optimizasyon",
            risk="low",
        )
        prop_id = prop["proposal_id"] if isinstance(prop, dict) else prop.get("id") if hasattr(prop, "get") else prop
        pending = self.core.evolution.pending_proposals()
        self.assertTrue(pending)
        if prop_id:
            self.core.evolution.review(prop_id, "approved", reviewer="user", notes="ok")
        self.assertIsNotNone(self.core.evolution.statistics())

    def test_cli_bridge_commands(self):
        buf = io.StringIO()
        with contextlib.redirect_stdout(buf):
            self.assertTrue(handle_core_command("jarvis durum", core=self.core))
            self.assertTrue(handle_core_command("jarvis ajanlar", core=self.core))
            self.assertTrue(handle_core_command("jarvis sinyaller", core=self.core))
            self.assertTrue(handle_core_command("jarvis evrim", core=self.core))
            self.assertFalse(handle_core_command("saat", core=self.core))
        out = buf.getvalue()
        self.assertIn("mycelium", out)
        self.assertIn("collective_memory", out)


if __name__ == "__main__":
    unittest.main()
