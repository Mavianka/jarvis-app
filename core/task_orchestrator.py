"""JARVIS merkezi görev orkestrasyon motoru."""
from agent_manager import get_agent
from agent_runtime import (
    get_task, update_task_status, complete_task, assign_task,
)
from core.task_coordinator import create_subtask
from agent_executor import execute_task


class TaskOrchestrator:
    """Uzman seçimi, dinamik ekip ve görev yürütme koordinasyonu."""

    def __init__(self, network, lifecycle, data_store):
        self.network = network
        self.lifecycle = lifecycle
        self.store = data_store

    @staticmethod
    def _active_state(state):
        if isinstance(state, dict):
            return state.get("state") == "active"
        return getattr(state, "state", None) == "active"

    def _select_agent(self, specialty):
        """İstenen uzmanlıkta etkin ve yaşam döngüsü uygun ajanı seç."""
        if not callable(getattr(self.network, "list_agents", None)):
            return None

        requested = specialty.strip().casefold()
        candidates = []

        for agent in self.network.list_agents():
            agent_id = agent.get("id")
            if not agent_id:
                continue
            if agent.get("status") != "active":
                continue
            if agent.get("specialty", "").strip().casefold() != requested:
                continue

            state = self.lifecycle.get_state(agent_id)
            if self._active_state(state):
                candidates.append(agent)

        candidates.sort(key=lambda item: item["id"])
        return candidates[0] if candidates else None

    @staticmethod
    def _identifier(result, key):
        # OrganizationCore kimlikleri doğrudan string döndürür.
        if isinstance(result, str):
            return result or None
        if not isinstance(result, dict):
            return None
        if not result.get("success"):
            return None
        value = result.get(key)
        if value:
            return value
        nested = result.get("team") or result.get("session")
        if isinstance(nested, dict):
            return nested.get("id")
        return None

    def _prepare_organization(self, parent, specifications, assignments):
        """Ekip ve araştırma oturumunu kur; legacy ağlarda pas geç."""
        organization = getattr(self.network, "organization", None)
        if organization is None:
            return None, None

        owner_id = parent["assigned_agent"]
        team_result = organization.create_team(
            name=f"{parent.get('title', 'Görev')} ekibi",
            purpose=f"Ana görev: {parent.get('title', '')}",
            creator=owner_id,
        )
        team_id = self._identifier(team_result, "team_id")
        if not team_id:
            raise RuntimeError("Dinamik araştırma ekibi oluşturulamadı.")

        members = {owner_id}
        members.update(agent["id"] for agent in assignments)

        for agent_id in sorted(members):
            if agent_id == owner_id:
                continue
            result = organization.add_team_member(
                team_id, agent_id, role="specialist"
            )
            if isinstance(result, dict) and not result.get("success"):
                raise RuntimeError(
                    result.get("message", "Ekip üyeliği eklenemedi.")
                )

        session_result = organization.create_research_session(
            title=parent.get("title", "Ortak araştırma"),
            purpose="Alt görevlerin uzman ajanlarla yürütülmesi",
            team_id=team_id,
        )
        session_id = self._identifier(session_result, "session_id")
        if not session_id:
            raise RuntimeError("Araştırma oturumu oluşturulamadı.")

        return team_id, session_id

    def _message(self, organization, sender, content, team_id, session_id):
        if organization is None:
            return
        organization.send_message(
            sender=sender,
            content=content,
            team_id=team_id,
            session_id=session_id,
        )

    def run(self, parent_task_id, subtasks, provider="gemini", model=None):
        if not isinstance(subtasks, list) or not subtasks:
            return {
                "success": False,
                "message": "En az bir alt görev tanımlanmalıdır.",
            }

        for item in subtasks:
            if not isinstance(item, dict):
                return {
                    "success": False,
                    "message": "Alt görevler sözlük biçiminde olmalıdır.",
                }
            for field in ("title", "description", "specialty"):
                if not isinstance(item.get(field), str) or not item[field].strip():
                    return {
                        "success": False,
                        "message": f"Alt görev alanı geçersiz: {field}",
                    }

        parent = get_task(parent_task_id)
        if parent is None:
            return {"success": False, "message": "Ana görev bulunamadı."}

        if parent.get("status") not in ("assigned", "running"):
            return {
                "success": False,
                "message": "Ana görev yürütmeye uygun durumda değil.",
            }

        owner_id = parent.get("assigned_agent")
        owner = get_agent(owner_id) if owner_id else None

        if owner is None or owner.get("status") != "active":
            return {
                "success": False,
                "message": "Ana görevin sorumlu ajanı etkin değil.",
            }

        if not self._active_state(self.lifecycle.get_state(owner_id)):
            return {
                "success": False,
                "message": "Ana ajanın yaşam döngüsü yürütmeye izin vermiyor.",
            }

        # Gerçek AgentNetwork üzerinde tüm uzmanları önceden seç.
        # Basit/legacy ağ nesnelerinde eski yürütme davranışını koru.
        dynamic = callable(getattr(self.network, "list_agents", None))
        assignments = []

        if dynamic:
            for index, specification in enumerate(subtasks, start=1):
                selected = self._select_agent(specification["specialty"])
                if selected is None:
                    return {
                        "success": False,
                        "message": (
                            f"{specification['specialty']} uzmanlığında "
                            "etkin ve çalışabilir ajan bulunamadı."
                        ),
                        "failed_index": index,
                        "stage": "agent_selection",
                    }
                assignments.append(selected)

        try:
            team_id, session_id = self._prepare_organization(
                parent, subtasks, assignments
            ) if dynamic else (None, None)
        except Exception as exc:
            return {
                "success": False,
                "message": f"Organizasyon kurulamadı: {exc}",
                "stage": "organization",
            }

        organization = getattr(self.network, "organization", None)

        if parent.get("status") == "assigned":
            if not update_task_status(parent_task_id, "running"):
                return {
                    "success": False,
                    "message": "Ana görev çalışır duruma alınamadı.",
                }

        results = []
        failures = []

        for index, specification in enumerate(subtasks, start=1):
            selected = assignments[index - 1] if dynamic else None

            created = create_subtask(
                parent_task_id=parent_task_id,
                title=specification["title"],
                description=specification["description"],
                specialty=specification["specialty"],
                created_by=owner_id,
                data_store=self.store,
            )

            if not created.get("success"):
                failures.append({
                    "index": index,
                    "stage": "creation",
                    "message": created.get(
                        "message", "Alt görev oluşturulamadı."
                    ),
                })
                break

            child = created["task"]

            if dynamic:
                assignment = assign_task(child["id"], selected["id"])
                if not assignment.get("success"):
                    failures.append({
                        "index": index,
                        "task_id": child["id"],
                        "stage": "assignment",
                        "message": assignment.get(
                            "message", "Uzman ajana atama başarısız."
                        ),
                    })
                    break

                self._message(
                    organization,
                    owner_id,
                    (
                        f"GÖREV BRİFİNGİ: {specification['title']}\n"
                        f"Açıklama: {specification['description']}\n"
                        f"Uzmanlık: {specification['specialty']}\n"
                        f"Görev kimliği: {child['id']}"
                    ),
                    team_id,
                    session_id,
                )

            execution = execute_task(
                child["id"],
                provider=provider,
                model=model,
                lifecycle=self.lifecycle,
            )

            if not execution.get("success"):
                failures.append({
                    "index": index,
                    "task_id": child["id"],
                    "stage": "execution",
                    "message": execution.get(
                        "message", "Alt görev başarısız."
                    ),
                    "error": execution.get("error"),
                })
                break

            result_text = execution["result"]
            agent_label = (
                selected.get("name") or selected["id"]
                if selected else execution.get("agent")
            )

            results.append({
                "task_id": child["id"],
                "title": specification["title"],
                "specialty": specification["specialty"],
                "agent": agent_label,
                "agent_id": selected["id"] if selected else None,
                "result": result_text,
            })

            if dynamic and organization is not None:
                self._message(
                    organization,
                    selected["id"],
                    (
                        f"GÖREV SONUCU: {specification['title']}\n"
                        f"Görev kimliği: {child['id']}\n"
                        f"Sonuç:\n{result_text}"
                    ),
                    team_id,
                    session_id,
                )
                organization.store_knowledge(
                    owner=selected["id"],
                    topic=specification["title"],
                    content=result_text,
                    evidence=[{"task_id": child["id"]}],
                    confidence=0.6,
                )

        if failures:
            update_task_status(parent_task_id, "failed")
            return {
                "success": False,
                "message": (
                    "Alt görevlerden biri tamamlanamadı; "
                    "ana görev başarısız olarak işaretlendi."
                ),
                "parent_task_id": parent_task_id,
                "team_id": team_id,
                "session_id": session_id,
                "completed_subtasks": results,
                "failures": failures,
            }

        combined = [
            (
                f"ALT GÖREV {index}: {item['title']}\n"
                f"UZMANLIK: {item['specialty']}\n"
                f"AJAN: {item.get('agent') or 'Belirtilmedi'}\n"
                f"SONUÇ:\n{item['result']}"
            )
            for index, item in enumerate(results, start=1)
        ]

        final_result = (
            f"ANA GÖREV: {parent.get('title', parent_task_id)}\n\n"
            "ALT GÖREV SONUÇLARI\n\n"
            + "\n\n---\n\n".join(combined)
        )

        if not complete_task(parent_task_id, final_result):
            update_task_status(parent_task_id, "failed")
            return {
                "success": False,
                "message": (
                    "Alt görevler tamamlandı ancak ana görev "
                    "sonucu kaydedilemedi."
                ),
                "parent_task_id": parent_task_id,
                "completed_subtasks": results,
            }

        return {
            "success": True,
            "message": "Ana görev ve tüm alt görevler tamamlandı.",
            "parent_task_id": parent_task_id,
            "completed_count": len(results),
            "team_id": team_id,
            "session_id": session_id,
            "results": results,
            "final_result": final_result,
        }
