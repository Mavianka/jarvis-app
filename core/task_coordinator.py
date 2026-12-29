"""JARVIS task coordination and delegation."""

import uuid
from datetime import datetime, timezone

from agent_manager import get_agent
from agent_runtime import assign_task, create_task, get_task, load_tasks, save_tasks
from core.data_store import DataStore


def _now():
    return datetime.now(timezone.utc).isoformat()


def _valid_text(value):
    return isinstance(value, str) and bool(value.strip())


def _active_agent(agent_id):
    if not _valid_text(agent_id):
        return None

    agent = get_agent(agent_id.strip())
    if not agent or agent.get("status") != "active":
        return None
    return agent


def create_subtask(
    parent_task_id,
    title,
    description,
    specialty,
    created_by,
    data_store=None,
):
    """Create a subtask and persist its parent relationship."""

    required = {
        "parent_task_id": parent_task_id,
        "title": title,
        "description": description,
        "specialty": specialty,
        "created_by": created_by,
    }
    if not all(_valid_text(value) for value in required.values()):
        return {
            "success": False,
            "message": "Tüm görev alanları dolu metin olmalıdır.",
        }

    parent_task_id = parent_task_id.strip()
    created_by = created_by.strip()

    actor = _active_agent(created_by)
    if actor is None:
        return {"success": False, "message": "Etkin oluşturan ajan bulunamadı."}

    parent = get_task(parent_task_id)
    if parent is None:
        return {"success": False, "message": "Ana görev bulunamadı."}

    if parent.get("assigned_agent") != created_by:
        return {"success": False, "message": "Ajan bu ana görevin sahibi değil."}

    if parent.get("status") not in ("assigned", "running"):
        return {
            "success": False,
            "message": "Ana görev alt görev oluşturabilecek durumda değil.",
        }

    result = create_task(title, description, specialty)
    if not result.get("success"):
        return result

    child = result["task"]
    store = data_store or DataStore()

    try:
        with store.transaction() as connection:
            connection.execute(
                """
                INSERT INTO task_links
                (child_task_id, parent_task_id, created_by, created_at)
                VALUES (?, ?, ?, ?)
                """,
                (child["id"], parent_task_id, created_by, _now()),
            )
    except Exception:
        # Best-effort compensation: task JSON and SQLite are separate stores.
        tasks = load_tasks()
        remaining = [
            task for task in tasks
            if task.get("id") != child["id"]
        ]
        save_tasks(remaining)
        raise

    return {
        "success": True,
        "message": "Alt görev oluşturuldu.",
        "task": child,
        "parent_task_id": parent_task_id,
    }


def request_delegation(task_id, delegated_by, delegated_to, data_store=None):
    """Create a delegation request without transferring the task yet."""

    if not all(_valid_text(value) for value in (
        task_id, delegated_by, delegated_to
    )):
        return {
            "success": False,
            "message": "Görev ve ajan kimlikleri dolu metin olmalıdır.",
        }

    task_id = task_id.strip()
    delegated_by = delegated_by.strip()
    delegated_to = delegated_to.strip()

    if delegated_by == delegated_to:
        return {
            "success": False,
            "message": "Ajan kendisine görev devredemez.",
        }

    source = _active_agent(delegated_by)
    target = _active_agent(delegated_to)

    if source is None or target is None:
        return {
            "success": False,
            "message": "Kaynak veya hedef ajan etkin değil.",
        }

    task = get_task(task_id)
    if task is None:
        return {"success": False, "message": "Görev bulunamadı."}

    if task.get("assigned_agent") != delegated_by:
        return {
            "success": False,
            "message": "Görev kaynak ajana atanmış değil.",
        }

    if task.get("status") != "assigned":
        return {
            "success": False,
            "message": "Görev devir için assigned durumunda olmalı.",
        }

    specialty = task.get("specialty")
    if not _valid_text(specialty):
        return {
            "success": False,
            "message": "Görevin uzmanlık alanı geçersiz.",
        }

    specialty = specialty.strip().casefold()

    if source.get("specialty", "").casefold() != specialty:
        return {
            "success": False,
            "message": "Kaynak ajanın uzmanlığı görevle eşleşmiyor.",
        }

    if target.get("specialty", "").casefold() != specialty:
        return {
            "success": False,
            "message": "Hedef ajanın uzmanlığı görevle eşleşmiyor.",
        }

    store = data_store or DataStore()
    delegation_id = "delegation_" + uuid.uuid4().hex[:12]

    with store.transaction() as connection:
        pending = connection.execute(
            """
            SELECT 1 FROM delegations
            WHERE task_id = ? AND status = 'pending'
            """,
            (task_id,),
        ).fetchone()

        if pending:
            return {
                "success": False,
                "message": "Bu görev için bekleyen bir devir talebi zaten var.",
            }

        connection.execute(
            """
            INSERT INTO delegations
            (delegation_id, task_id, delegated_by, delegated_to,
             status, created_at)
            VALUES (?, ?, ?, ?, 'pending', ?)
            """,
            (delegation_id, task_id, delegated_by, delegated_to, _now()),
        )

    return {
        "success": True,
        "message": "Görev devir talebi oluşturuldu.",
        "delegation_id": delegation_id,
        "status": "pending",
    }


def resolve_delegation(delegation_id, agent_id, accept, data_store=None):
    """Accept or reject a delegation request as its intended recipient."""

    if not _valid_text(delegation_id) or not _valid_text(agent_id):
        return {
            "success": False,
            "message": "Devir ve ajan kimlikleri dolu metin olmalıdır.",
        }

    if not isinstance(accept, bool):
        return {
            "success": False,
            "message": "Kabul kararı boolean olmalı.",
        }

    delegation_id = delegation_id.strip()
    agent_id = agent_id.strip()

    target = _active_agent(agent_id)
    if target is None:
        return {
            "success": False,
            "message": "Etkin hedef ajan bulunamadı.",
        }

    store = data_store or DataStore()
    transferred_task_id = None
    source_id = None

    try:
        # Keep the SQLite write transaction open while checking and updating.
        # This serializes competing resolutions using this database.
        with store.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM delegations WHERE delegation_id = ?",
                (delegation_id,),
            ).fetchone()

            if row is None:
                return {
                    "success": False,
                    "message": "Devir talebi bulunamadı.",
                }

            if row["delegated_to"] != agent_id:
                return {
                    "success": False,
                    "message": "Bu devir talebi başka bir ajana ait.",
                }

            if row["status"] != "pending":
                return {
                    "success": False,
                    "message": "Devir talebi daha önce sonuçlandırılmış.",
                }

            task_id = row["task_id"]
            source_id = row["delegated_by"]

            if accept:
                task = get_task(task_id)

                if (
                    task is None
                    or task.get("assigned_agent") != source_id
                    or task.get("status") != "assigned"
                ):
                    return {
                        "success": False,
                        "message": "Görev artık devredilebilir durumda değil.",
                    }

                specialty = task.get("specialty", "").casefold()
                if target.get("specialty", "").casefold() != specialty:
                    return {
                        "success": False,
                        "message": "Hedef ajanın uzmanlığı artık görevle eşleşmiyor.",
                    }

                transfer = assign_task(task_id, agent_id)
                if not transfer.get("success"):
                    return transfer

                transferred_task_id = task_id
                new_status = "accepted"
            else:
                new_status = "declined"

            updated = connection.execute(
                """
                UPDATE delegations
                SET status = ?, completed_at = ?
                WHERE delegation_id = ? AND status = 'pending'
                """,
                (new_status, _now(), delegation_id),
            )

            if updated.rowcount != 1:
                raise RuntimeError("Devir talebi eşzamanlı olarak değiştirilmiş.")

    except Exception:
        # Best-effort compensation if SQLite fails after JSON assignment.
        if transferred_task_id is not None and source_id is not None:
            assign_task(transferred_task_id, source_id)
        raise

    return {
        "success": True,
        "message": (
            "Görev devri kabul edildi."
            if accept else "Görev devri reddedildi."
        ),
        "delegation_id": delegation_id,
        "status": new_status,
    }
