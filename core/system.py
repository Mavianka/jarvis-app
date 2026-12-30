"""JARVIS bütünleşik sistem çekirdeği."""

from core.data_store import DataStore
from core.event_bus import EventBus
from core.agent_network import AgentNetwork
from core.agent_lifecycle import AgentLifecycle
from core.task_orchestrator import TaskOrchestrator
from core.mycelium_substrate import MyceliumSubstrate
from core.agent_worker import AgentWorker
from core.agent_ecosystem import AgentEcosystem
from core.collective_memory import CollectiveMemory
from core.agent_clusters import AgentClusters
from core.agent_lab import AgentLab
from core.ecological_evolution import EcologicalEvolution
from core.capability_center import CapabilityCenter
from core.model_manager import ModelManager


class JARVISCore:

    def __init__(self, db_path="collaboration.db",
                 registry_path=None):

        self.store = DataStore(db_path)
        self.events = EventBus(data_store=self.store)

        self.network = AgentNetwork(
            self.store,
            self.events,
            registry_path=registry_path,
        )

        self.lifecycle = AgentLifecycle(
            self.network,
            self.store,
            self.events,
        )

        self.organization = self.network.organization

        self.substrate = MyceliumSubstrate(
            self.store,
            self.events,
            self.network,
            self.lifecycle,
        )

        self.mycelium = self.substrate

        self.worker = AgentWorker(
            self.substrate,
            self.network,
            self.lifecycle,
        )

        self.ecosystem = AgentEcosystem(
            self.network,
            self.lifecycle,
            self.worker,
        )

        self.memory = CollectiveMemory(
            self.store,
            self.events,
            self.network,
        )

        self.clusters = AgentClusters(
            self.network,
            self.lifecycle,
            self.events,
            self.store,
        )

        self.agent_lab = AgentLab(
            self.store,
            self.events,
            self.network,
            self.lifecycle,
        )

        self.evolution = EcologicalEvolution(
            self.store,
            self.events,
            self.network,
            self.lifecycle,
            self.substrate,
            self.clusters,
            self.agent_lab,
        )

        self.capabilities = CapabilityCenter(
            self.store,
            self.events,
            self.network,
        )

        self.models = ModelManager(
            self.store,
            self.events,
        )

        self.orchestrator = TaskOrchestrator(
            self.network,
            self.lifecycle,
            self.store,
        )

    def execute_task(self, task_id, provider=None, model=None):
        from agent_executor import execute_task

        return execute_task(
            task_id,
            provider=provider or self.models.default_provider,
            model=model,
            lifecycle=self.lifecycle,
            model_manager=self.models,
        )

    def orchestrate_task(
        self, task_id, subtasks, provider="gemini", model=None
    ):
        return self.orchestrator.run(
            task_id,
            subtasks,
            provider=provider,
            model=model,
        )

    def start_ecosystem(self):
        return self.ecosystem.start()

    def stop_ecosystem(self):
        self.ecosystem.stop()

    def ecosystem_status(self):
        return self.ecosystem.status()

    def model_status(self):
        return self.models.status()
