"""
JARVIS Agent Management System
Uzman yapay zeka ajanlarının kaydı ve yönetimi.
"""

import json
from pathlib import Path
from datetime import datetime, timezone

AGENT_DIR = Path(__file__).resolve().parent / "agents"
REGISTRY_FILE = AGENT_DIR / "registry.json"


def initialize_agent_system():
    """Ajan sisteminin veri klasörünü ve kayıt dosyasını hazırlar."""
    AGENT_DIR.mkdir(parents=True, exist_ok=True)

    if not REGISTRY_FILE.exists():
        REGISTRY_FILE.write_text(
            json.dumps(
                {"agents": []},
                ensure_ascii=False,
                indent=4
            ),
            encoding="utf-8"
        )

    return True


def load_agents():
    """Kayıtlı ajanları yükler."""
    initialize_agent_system()

    try:
        data = json.loads(REGISTRY_FILE.read_text(encoding="utf-8"))
        agents = data.get("agents")

        if not isinstance(agents, list):
            raise ValueError("Ajan kayıt biçimi geçersiz.")

        return agents

    except (json.JSONDecodeError, OSError, ValueError) as error:
        raise RuntimeError(f"Ajan kayıtları yüklenemedi: {error}") from error


def save_agents(agents):
    """Ajan kayıtlarını güvenli biçimde kaydeder."""
    if not isinstance(agents, list):
        raise ValueError("Ajan listesi geçersiz.")

    initialize_agent_system()

    temporary_file = REGISTRY_FILE.with_suffix(".tmp")

    temporary_file.write_text(
        json.dumps(
            {"agents": agents},
            ensure_ascii=False,
            indent=4
        ),
        encoding="utf-8"
    )

    temporary_file.replace(REGISTRY_FILE)


def register_agent(
    name,
    specialty,
    instructions,
    capabilities=None
):
    """Yeni bir uzman ajan kaydeder."""

    name = name.strip()
    specialty = specialty.strip()
    instructions = instructions.strip()

    if not name or not specialty or not instructions:
        return {
            "success": False,
            "message": "Ajan adı, uzmanlığı ve talimatları zorunludur."
        }

    agents = load_agents()

    if any(agent["name"].casefold() == name.casefold() for agent in agents):
        return {
            "success": False,
            "message": "Bu isimde bir ajan zaten kayıtlı."
        }

    agent = {
        "id": f"agent_{len(agents) + 1:04d}",
        "name": name,
        "specialty": specialty,
        "instructions": instructions,
        "capabilities": capabilities or [],
        "status": "active",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "version": 1
    }

    agents.append(agent)
    save_agents(agents)

    return {
        "success": True,
        "message": "Ajan başarıyla kaydedildi.",
        "agent": agent
    }


def list_agents():
    """Kayıtlı bütün ajanları listeler."""
    return load_agents()


def get_agent(agent_id):
    """Kimliğine göre ajan bulur."""
    for agent in load_agents():
        if agent["id"] == agent_id:
            return agent

    return None


def set_agent_status(agent_id, status):
    """Ajanı etkinleştirir veya devre dışı bırakır."""
    if status not in ("active", "inactive"):
        return False

    agents = load_agents()

    for agent in agents:
        if agent["id"] == agent_id:
            agent["status"] = status
            save_agents(agents)
            return True

    return False


def remove_agent(agent_id):
    """Ajan kaydını siler."""
    agents = load_agents()
    updated_agents = [
        agent for agent in agents
        if agent["id"] != agent_id
    ]

    if len(updated_agents) == len(agents):
        return False

    save_agents(updated_agents)
    return True
