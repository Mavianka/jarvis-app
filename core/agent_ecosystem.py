"""JARVIS - Otonom Ajan Ekosistemi Yoneticisi."""

import threading
import time


class AgentEcosystem:
    def __init__(
        self,
        network,
        lifecycle,
        worker,
        scan_interval=5,
        max_workers=4,
    ):
        self.network = network
        self.lifecycle = lifecycle
        self.worker = worker
        self.scan_interval = max(1, float(scan_interval))
        self.max_workers = max(1, int(max_workers))

        self._stop_event = threading.Event()
        self._thread = None
        self._lock = threading.RLock()
        self._managed_agents = set()
        self._last_scan = None

    def _eligible_agents(self):
        eligible = []

        for agent in self.network.list_agents():
            agent_id = agent.get("id")
            if not agent_id:
                continue

            state = self.lifecycle.get_state(agent_id)
            if not state or state.get("state") != "active":
                continue

            eligible.append(agent_id)

        return eligible

    def reconcile(self):
        eligible = self._eligible_agents()
        active = set(self.worker.active_workers())

        for agent_id in list(active):
            if agent_id not in eligible:
                self.worker.stop_agent(agent_id)

        active = set(self.worker.active_workers())
        capacity = max(0, self.max_workers - len(active))

        started = []

        for agent_id in eligible:
            if capacity <= 0:
                break

            if agent_id in active:
                continue

            if self.worker.start_agent(agent_id):
                started.append(agent_id)
                capacity -= 1

        self._managed_agents = set(eligible)
        self._last_scan = time.time()

        return {
            "eligible": len(eligible),
            "active": len(self.worker.active_workers()),
            "started": started,
            "capacity": capacity,
        }

    def run_once(self):
        return self.reconcile()

    def _loop(self):
        while not self._stop_event.is_set():
            try:
                self.reconcile()
            except Exception:
                pass

            self._stop_event.wait(self.scan_interval)

    def start(self):
        with self._lock:
            if self._thread and self._thread.is_alive():
                return False

            self._stop_event.clear()

            self._thread = threading.Thread(
                target=self._loop,
                name="jarvis-agent-ecosystem",
                daemon=True,
            )

            self._thread.start()
            return True

    def stop(self):
        self._stop_event.set()

        with self._lock:
            if self._thread and self._thread.is_alive():
                self._thread.join(timeout=5)

        self.worker.stop_all()

    def status(self):
        return {
            "running": bool(
                self._thread and self._thread.is_alive()
            ),
            "managed_agents": len(self._managed_agents),
            "active_workers": self.worker.active_workers(),
            "max_workers": self.max_workers,
            "last_scan": self._last_scan,
        }
