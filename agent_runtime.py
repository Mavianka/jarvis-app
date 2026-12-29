"""
JARVIS Agent Runtime
Uzman ajanların görev yönetimi ve yönlendirme motoru.
"""

import json
import uuid
from pathlib import Path
from datetime import datetime, timezone

from agent_manager import load_agents, get_agent


AGENT_DIR = Path(__file__).resolve().parent / "agents"
TASK_FILE = AGENT_DIR / "tasks.json"

VALID_STATUSES = (
    "pending",
    "assigned",
    "running",
    "completed",
    "failed",
    "cancelled"
)


def initialize_runtime():
    """Görev kayıt sistemini hazırlar."""
    AGENT_DIR.mkdir(parents=True, exist_ok=True)

    if not TASK_FILE.exists():
        TASK_FILE.write_text(
            json.dumps(
                {"tasks": []},
                ensure_ascii=False,
                indent=4
            ),
            encoding="utf-8"
        )

    return True


def load_tasks():
    """Görev kayıtlarını yükler."""
    initialize_runtime()

    try:
        data = json.loads(TASK_FILE.read_text(encoding="utf-8"))
        tasks = data.get("tasks")

        if not isinstance(tasks, list):
            raise ValueError("Görev kayıt biçimi geçersiz.")

        return tasks

    except (OSError, json.JSONDecodeError, ValueError) as error:
        raise RuntimeError(
            f"Görev kayıtları yüklenemedi: {error}"
        ) from error


def save_tasks(tasks):
    """Görev kayıtlarını geçici dosya üzerinden kaydeder."""
    if not isinstance(tasks, list):
        raise ValueError("Görev listesi geçersiz.")

    initialize_runtime()

    temporary_file = TASK_FILE.with_suffix(".tmp")

    temporary_file.write_text(
        json.dumps(
            {"tasks": tasks},
            ensure_ascii=False,
            indent=4
        ),
        encoding="utf-8"
    )

    temporary_file.replace(TASK_FILE)


def create_task(title, description, specialty):
    """Yeni bir görev oluşturur."""

    title = title.strip()
    description = description.strip()
    specialty = specialty.strip()

    if not title or not description or not specialty:
        return {
            "success": False,
            "message": "Görev başlığı, açıklaması ve uzmanlığı zorunludur."
        }

    tasks = load_tasks()

    task = {
        "id": "task_" + uuid.uuid4().hex[:12],
        "title": title,
        "description": description,
        "specialty": specialty,
        "status": "pending",
        "assigned_agent": None,
        "result": None,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "updated_at": datetime.now(timezone.utc).isoformat()
    }

    tasks.append(task)
    save_tasks(tasks)

    return {
        "success": True,
        "message": "Görev oluşturuldu.",
        "task": task
    }


def find_agent_for_task(specialty):
    """Uzmanlık alanına uygun etkin ajanı bulur."""

    specialty = specialty.strip().casefold()

    agents = load_agents()

    matches = [
        agent for agent in agents
        if agent.get("status") == "active"
        and agent.get("specialty", "").casefold() == specialty
    ]

    if not matches:
        return None

    return matches[0]


def assign_task(task_id, agent_id=None):
    """Görevi belirtilen veya uygun ajana atar."""

    tasks = load_tasks()

    task = next(
        (item for item in tasks if item["id"] == task_id),
        None
    )

    if task is None:
        return {
            "success": False,
            "message": "Görev bulunamadı."
        }

    if task["status"] not in ("pending", "assigned"):
        return {
            "success": False,
            "message": "Bu görevin mevcut durumunda atama yapılamaz."
        }

    if agent_id:
        agent = get_agent(agent_id)

        if agent is None or agent.get("status") != "active":
            return {
                "success": False,
                "message": "Etkin ajan bulunamadı."
            }

        if agent.get("specialty", "").casefold() != task["specialty"].casefold():
            return {
                "success": False,
                "message": "Ajanın uzmanlığı görevle eşleşmiyor."
            }
    else:
        agent = find_agent_for_task(task["specialty"])

    if agent is None:
        return {
            "success": False,
            "message": "Uygun etkin uzman ajan bulunamadı."
        }

    task["assigned_agent"] = agent["id"]
    task["status"] = "assigned"
    task["updated_at"] = datetime.now(timezone.utc).isoformat()

    save_tasks(tasks)

    return {
        "success": True,
        "message": "Görev ajana atandı.",
        "task": task,
        "agent": agent
    }


def update_task_status(task_id, status):
    """Görev durumunu günceller."""

    if status not in VALID_STATUSES:
        return False

    tasks = load_tasks()

    for task in tasks:
        if task["id"] == task_id:
            task["status"] = status
            task["updated_at"] = datetime.now(timezone.utc).isoformat()
            save_tasks(tasks)
            return True

    return False


def complete_task(task_id, result):
    """Görevi tamamlar ve sonucunu kaydeder."""

    if not isinstance(result, str) or not result.strip():
        return False

    tasks = load_tasks()

    for task in tasks:
        if task["id"] == task_id:
            if task["status"] != "running":
                return False

            task["result"] = result.strip()
            task["status"] = "completed"
            task["updated_at"] = datetime.now(timezone.utc).isoformat()

            save_tasks(tasks)
            return True

    return False


def get_task(task_id):
    """Kimliğine göre görev getirir."""

    for task in load_tasks():
        if task["id"] == task_id:
            return task

    return None


def list_tasks(status=None):
    """Görevleri isteğe bağlı durum filtresiyle listeler."""

    tasks = load_tasks()

    if status is None:
        return tasks

    if status not in VALID_STATUSES:
        return []

    return [
        task for task in tasks
        if task["status"] == status
    ]
