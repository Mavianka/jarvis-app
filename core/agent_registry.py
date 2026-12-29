import json
from pathlib import Path

from core.data_store import DataStore


def sync_registry(registry_path=None, data_store=None):
    """Mevcut ajan kayitlarini ortak depoya aktarir."""

    if registry_path is None:
        registry_path = (
            Path(__file__).resolve().parent.parent
            / "agents" / "registry.json"
        )

    registry_path = Path(registry_path)

    if data_store is None:
        data_store = DataStore()

    with registry_path.open("r", encoding="utf-8") as file:
        registry = json.load(file)

    if not isinstance(registry, dict):
        raise ValueError("Gecersiz ajan kayit dosyasi.")

    agents = registry.get("agents")

    if not isinstance(agents, list) or not agents:
        raise ValueError("Ajan listesi bos veya gecersiz.")

    prepared = []
    seen_ids = set()

    for agent in agents:
        if not isinstance(agent, dict):
            raise ValueError("Gecersiz ajan kaydi.")

        agent_id = agent.get("id")
        name = agent.get("name")
        specialty = agent.get("specialty")

        if not all(
            isinstance(value, str) and value.strip()
            for value in (agent_id, name, specialty)
        ):
            raise ValueError("Ajan kimligi, adi ve uzmanligi zorunludur.")

        if agent_id in seen_ids:
            raise ValueError("Tekrarlanan ajan kimligi: " + agent_id)

        seen_ids.add(agent_id)

        instructions = agent.get("instructions", "")
        capabilities = agent.get("capabilities", [])
        status = agent.get("status", "active")
        created_at = agent.get("created_at", "")

        if not isinstance(instructions, str):
            raise ValueError("Ajan talimatlari metin olmalidir.")

        if not isinstance(capabilities, list):
            raise ValueError("Ajan yetenekleri liste olmalidir.")

        if not isinstance(status, str) or not status.strip():
            raise ValueError("Gecersiz ajan durumu.")

        if not isinstance(created_at, str):
            raise ValueError("Gecersiz olusturma tarihi.")

        metadata = {
            "instructions": instructions,
            "capabilities": capabilities,
            "version": agent.get("version"),
            "source": "agents/registry.json"
        }

        prepared.append((
            agent_id,
            name,
            specialty,
            status,
            json.dumps(metadata, ensure_ascii=False),
            created_at
        ))

    with data_store.transaction() as connection:
        for record in prepared:
            connection.execute(
                """
                INSERT INTO agents (
                    agent_id, name, specialty,
                    status, metadata, created_at
                )
                VALUES (?, ?, ?, ?, ?, ?)
                ON CONFLICT(agent_id) DO UPDATE SET
                    name = excluded.name,
                    specialty = excluded.specialty,
                    status = excluded.status,
                    metadata = excluded.metadata
                """,
                record
            )

    return {
        "success": True,
        "count": len(prepared),
        "agent_ids": sorted(seen_ids)
    }
