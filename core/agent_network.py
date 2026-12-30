"""JARVIS ajan ağı: kayıt, ortak depo ve organizasyon entegrasyonu."""

import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path

from core.agent_registry import sync_registry
from core.organization import OrganizationCore


def _now():
    return datetime.now(timezone.utc).isoformat()


class AgentNetwork:
    """Ajan kayıtları ve ortak organizasyon altyapısı arasındaki bağlantı."""

    def __init__(self, data_store, event_bus, registry_path=None):
        self.store = data_store
        self.events = event_bus
        self.lock = threading.RLock()
        self._lifecycle = None
        self._lifecycle_authority = object()

        if registry_path is None:
            registry_path = (
                Path(__file__).resolve().parent.parent
                / "agents" / "registry.json"
            )

        self.registry_path = Path(registry_path)
        self.registry_path.parent.mkdir(parents=True, exist_ok=True)

        if not self.registry_path.exists():
            self._write_agents([])

        self.organization = OrganizationCore(
            data_store,
            event_bus,
            agent_exists=self.agent_exists,
        )
        self.sync()

    def attach_lifecycle(self, lifecycle):
        """Yaşam döngüsü yöneticisini bir kez çekirdeğe bağlar."""
        with self.lock:
            if self._lifecycle is not None and self._lifecycle is not lifecycle:
                raise RuntimeError("Ağa zaten bir yaşam döngüsü yöneticisi bağlı.")
            self._lifecycle = lifecycle
            return self._lifecycle_authority

    def _read_agents(self):
        try:
            data = json.loads(self.registry_path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise RuntimeError("Ajan kayıtları okunamadı.") from error

        if not isinstance(data, dict):
            raise ValueError("Ajan kayıt dosyası geçersiz.")

        agents = data.get("agents")
        if not isinstance(agents, list):
            raise ValueError("Ajan listesi geçersiz.")

        return agents

    def _write_agents(self, agents):
        temporary = self.registry_path.with_suffix(".tmp")
        temporary.write_text(
            json.dumps({"agents": agents}, ensure_ascii=False, indent=4),
            encoding="utf-8",
        )
        temporary.replace(self.registry_path)

    def list_agents(self):
        with self.lock:
            return self._read_agents()

    def get_agent(self, agent_id):
        if not isinstance(agent_id, str) or not agent_id.strip():
            return None
        with self.lock:
            return next(
                (item for item in self._read_agents()
                 if item.get("id") == agent_id),
                None,
            )

    def agent_exists(self, agent_id):
        return self.get_agent(agent_id) is not None

    def sync(self):
        """JSON kayıtlarını SQLite ortak deposuyla eşitler."""
        with self.lock:
            agents = self._read_agents()
            if not agents:
                return {"success": True, "count": 0, "agent_ids": []}
            return sync_registry(
                registry_path=self.registry_path,
                data_store=self.store,
            )

    def register_agent(
        self, name, specialty, instructions, capabilities=None
    ):
        values = (name, specialty, instructions)
        if any(not isinstance(value, str) or not value.strip()
               for value in values):
            raise ValueError("Ajan bilgileri boş olamaz.")

        if capabilities is None:
            capabilities = []
        if not isinstance(capabilities, list):
            raise TypeError("Yetenekler liste olmalıdır.")

        with self.lock:
            agents = self._read_agents()

            if any(
                item.get("name", "").casefold() == name.strip().casefold()
                for item in agents
            ):
                raise ValueError("Bu isimde bir ajan zaten kayıtlı.")

            agent = {
                "id": "agent_" + uuid.uuid4().hex,
                "name": name.strip(),
                "specialty": specialty.strip(),
                "instructions": instructions.strip(),
                "capabilities": capabilities,
                "status": "active",
                "created_at": _now(),
                "version": 1,
            }

            agents.append(agent)
            self._write_agents(agents)

            try:
                self.sync()
                if self._lifecycle is not None:
                    self._lifecycle.register_agent(agent)
            except Exception:
                agents.remove(agent)
                self._write_agents(agents)
                self.sync()
                raise

            self.events.publish(
                event_type="agent.registered",
                source="agent_network",
                payload={"agent_id": agent["id"]},
            )
            return agent

    def set_agent_status(self, agent_id, status):
        if status not in ("active", "inactive"):
            raise ValueError("Geçersiz ajan durumu.")
        raise PermissionError(
            "Ajan durumu yalnızca AgentLifecycle üzerinden değiştirilebilir."
        )

    def _set_agent_status_from_lifecycle(
        self, agent_id, status, authority=None
    ):
        if authority is not self._lifecycle_authority:
            raise PermissionError("Geçersiz yaşam döngüsü yetkisi.")
        if status not in ("active", "inactive"):
            raise ValueError("Geçersiz ajan durumu.")

        with self.lock:
            agents = self._read_agents()
            target = next(
                (item for item in agents if item.get("id") == agent_id),
                None,
            )
            if target is None:
                return False

            old_status = target.get("status")
            if old_status == status:
                return True

            target["status"] = status
            self._write_agents(agents)

            try:
                self.sync()
            except Exception:
                target["status"] = old_status
                self._write_agents(agents)
                raise

            self.events.publish(
                event_type="agent.status_changed",
                source="agent_network",
                payload={
                    "agent_id": agent_id,
                    "old_status": old_status,
                    "new_status": status,
                },
            )
            return True

    def create_team(self, name, purpose, creator):
        return self.organization.create_team(name, purpose, creator)

    def add_team_member(self, team_id, agent_id, role="member"):
        return self.organization.add_team_member(team_id, agent_id, role)

    def send_message(self, sender, content, recipient=None, **kwargs):
        return self.organization.send_message(
            sender, content, recipient=recipient, **kwargs
        )

    def evaluate_agent(self, agent_id, scores, evaluator):
        return self.organization.evaluate_agent(agent_id, scores, evaluator)
