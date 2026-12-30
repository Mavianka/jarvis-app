"""JARVIS - Merkezsiz Miselyum Ajan Calisma Motoru."""

import threading
import time

from agent_executor import execute_task
from agent_runtime import create_task, get_task, assign_task


class AgentWorker:
    def __init__(self, substrate, network, lifecycle, max_workers=4):
        self.substrate = substrate
        self.network = network
        self.lifecycle = lifecycle
        self._stop_events = {}
        self._threads = {}
        self.max_workers = max(1, int(max_workers))
        self._lock = threading.RLock()

    def _agent_ready(self, agent_id):
        agent = self.network.get_agent(agent_id)
        if agent is None:
            return None

        state = self.lifecycle.get_state(agent_id)
        if not state or state.get("state") != "active":
            return None

        return agent

    def run_once(self, agent_id, provider="gemini", model=None):
        agent = self._agent_ready(agent_id)
        if agent is None:
            return {
                "success": False,
                "worked": False,
                "message": "Ajan etkin degil."
            }

        signal = self.substrate.claim_next(agent_id)
        if signal is None:
            return {
                "success": True,
                "worked": False,
                "message": "Uygun sinyal yok."
            }

        signal_id = signal["signal_id"]

        try:
            payload = signal["payload"]

            if not isinstance(payload, dict):
                raise ValueError("Gecersiz sinyal icerigi.")

            task_id = payload.get("task_id")

            if task_id:
                task = get_task(task_id)

                if task is None:
                    raise ValueError("Gorev bulunamadi.")

                specialty = task.get("specialty", "")
                if specialty.casefold() != agent["specialty"].casefold():
                    raise PermissionError("Uzmanlik uyusmazligi.")

                if task.get("status") == "pending":
                    assigned = assign_task(task_id, agent_id)
                    if not assigned.get("success"):
                        raise RuntimeError("Gorev atanamadi.")

                elif task.get("status") == "assigned":
                    if task.get("assigned_agent") != agent_id:
                        raise PermissionError("Gorev baska ajana ait.")

                else:
                    raise ValueError(
                        "Gorev mevcut durumunda yurutulemez."
                    )

            else:
                title = payload.get("title")
                description = payload.get("description")
                specialty = payload.get(
                    "specialty", agent["specialty"]
                )

                if not all(
                    isinstance(x, str) and x.strip()
                    for x in (title, description, specialty)
                ):
                    raise ValueError("Gorev bilgileri eksik.")

                if specialty.casefold() != agent["specialty"].casefold():
                    raise PermissionError("Uzmanlik uyusmazligi.")

                created = create_task(
                    title, description, specialty
                )

                if not created.get("success"):
                    raise RuntimeError("Gorev olusturulamadi.")

                task_id = created["task"]["id"]
                assigned = assign_task(task_id, agent_id)

                if not assigned.get("success"):
                    raise RuntimeError("Gorev atanamadi.")

            result = execute_task(
                task_id,
                provider=provider,
                model=model,
                lifecycle=self.lifecycle
            )

            if not result.get("success"):
                self.substrate.fail(
                    signal_id,
                    agent_id,
                    result.get("error", "Gorev basarisiz.")
                )
                return {
                    "success": False,
                    "worked": True,
                    "signal_id": signal_id,
                    "task_id": task_id,
                    "error": result.get("error")
                }

            self.substrate.complete(
                signal_id,
                agent_id,
                {
                    "task_id": task_id,
                    "agent_id": agent_id,
                    "result": result.get("result", "")
                }
            )

            return {
                "success": True,
                "worked": True,
                "signal_id": signal_id,
                "task_id": task_id,
                "result": result.get("result")
            }

        except Exception as error:
            try:
                self.substrate.fail(
                    signal_id,
                    agent_id,
                    f"{type(error).__name__}: {error}"
                )
            except Exception:
                pass

            return {
                "success": False,
                "worked": True,
                "signal_id": signal_id,
                "error": str(error)
            }

    def run(self, agent_id, provider="gemini", model=None,
            idle_sleep=1.0):
        idle_sleep = max(0.2, min(float(idle_sleep), 60.0))

        event = self._stop_events.setdefault(agent_id, threading.Event())
        while not event.is_set():
            agent = self._agent_ready(agent_id)

            if agent is None:
                break

            outcome = self.run_once(
                agent_id,
                provider=provider,
                model=model
            )

            if not outcome.get("worked"):
                event.wait(idle_sleep)

        return {"success": True, "agent_id": agent_id}

    def start_agent(self, agent_id, provider="gemini",
                    model=None, idle_sleep=1.0):
        with self._lock:
            existing = self._threads.get(agent_id)

            if existing and existing.is_alive():
                return False

            active_count = sum(
                1 for thread in self._threads.values()
                if thread.is_alive()
            )
            if active_count >= self.max_workers:
                return False

            if self._agent_ready(agent_id) is None:
                return False

            self._stop_events[agent_id] = threading.Event()

            thread = threading.Thread(
                target=self.run,
                args=(agent_id, provider, model, idle_sleep),
                name=f"jarvis-worker-{agent_id}",
                daemon=True
            )

            self._threads[agent_id] = thread
            thread.start()
            return True

    def stop_agent(self, agent_id):
        with self._lock:
            thread = self._threads.get(agent_id)
            if thread is None:
                return False

            self._stop_events[agent_id].set()
            return True

    def stop_all(self):
        for event in self._stop_events.values():
            event.set()

    def active_workers(self):
        with self._lock:
            return [
                agent_id
                for agent_id, thread in self._threads.items()
                if thread.is_alive()
            ]
