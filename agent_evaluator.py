"""
JARVIS Agent Evaluator
Uzman ajanların görev sonuçlarını değerlendirme altyapısı.
"""

import json
import uuid
from pathlib import Path
from datetime import datetime, timezone

from agent_runtime import get_task

AGENT_DIR = Path(__file__).resolve().parent / "agents"
EVALUATION_FILE = AGENT_DIR / "evaluations.json"

CRITERIA = (
    "task_relevance",
    "clarity",
    "consistency",
    "completeness",
    "evidence_discipline",
)


def initialize_evaluator():
    AGENT_DIR.mkdir(parents=True, exist_ok=True)
    if not EVALUATION_FILE.exists():
        EVALUATION_FILE.write_text(
            json.dumps({"evaluations": []}, ensure_ascii=False, indent=4),
            encoding="utf-8",
        )
    return True


def load_evaluations():
    initialize_evaluator()
    try:
        data = json.loads(EVALUATION_FILE.read_text(encoding="utf-8"))
        evaluations = data.get("evaluations")
        if not isinstance(evaluations, list):
            raise ValueError("Değerlendirme kayıt biçimi geçersiz.")
        return evaluations
    except (OSError, json.JSONDecodeError, ValueError) as error:
        raise RuntimeError(
            f"Değerlendirmeler yüklenemedi: {error}"
        ) from error


def save_evaluations(evaluations):
    if not isinstance(evaluations, list):
        raise ValueError("Değerlendirme listesi geçersiz.")

    initialize_evaluator()
    temporary_file = EVALUATION_FILE.with_suffix(".tmp")
    temporary_file.write_text(
        json.dumps({"evaluations": evaluations}, ensure_ascii=False, indent=4),
        encoding="utf-8",
    )
    temporary_file.replace(EVALUATION_FILE)


def evaluate_task(
    task_id,
    scores,
    strengths=None,
    weaknesses=None,
    notes="",
    reviewer_agent_id=None,
    evaluation_method="manual",
):
    """Tamamlanmış görevi beş ölçütte değerlendirir."""

    task = get_task(task_id)

    if task is None:
        return {"success": False, "message": "Görev bulunamadı."}

    if task.get("status") != "completed":
        return {
            "success": False,
            "message": "Yalnızca tamamlanmış görevler değerlendirilebilir.",
        }

    if not isinstance(scores, dict):
        return {"success": False, "message": "Puanlar sözlük biçiminde olmalıdır."}

    if set(scores) != set(CRITERIA):
        return {
            "success": False,
            "message": "Beş değerlendirme ölçütünün tamamı gereklidir.",
        }

    for criterion in CRITERIA:
        value = scores[criterion]
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return {
                "success": False,
                "message": f"{criterion} puanı sayısal olmalıdır.",
            }
        if not 0 <= value <= 100:
            return {
                "success": False,
                "message": f"{criterion} puanı 0-100 arasında olmalıdır.",
            }

    for field_name, value in (
        ("Güçlü yönler", strengths),
        ("Zayıf yönler", weaknesses),
    ):
        if value is not None:
            if not isinstance(value, list) or not all(
                isinstance(item, str) for item in value
            ):
                return {
                    "success": False,
                    "message": f"{field_name} metinlerden oluşan liste olmalıdır.",
                }

    if not isinstance(notes, str):
        return {"success": False, "message": "Notlar metin olmalıdır."}

    if reviewer_agent_id is not None and (
        not isinstance(reviewer_agent_id, str) or not reviewer_agent_id.strip()
    ):
        return {"success": False, "message": "Hakem ajan kimliği geçersiz."}

    if evaluation_method not in ("manual", "model"):
        return {"success": False, "message": "Değerlendirme yöntemi geçersiz."}

    normalized_scores = {
        criterion: round(scores[criterion], 2)
        for criterion in CRITERIA
    }

    overall_score = round(
        sum(normalized_scores.values()) / len(CRITERIA), 2
    )

    evaluation = {
        "id": "eval_" + uuid.uuid4().hex[:12],
        "task_id": task_id,
        "agent_id": task.get("assigned_agent"),
        "reviewer_agent_id": reviewer_agent_id,
        "evaluation_method": evaluation_method,
        "scores": normalized_scores,
        "overall_score": overall_score,
        "strengths": strengths or [],
        "weaknesses": weaknesses or [],
        "notes": notes,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    evaluations = load_evaluations()
    evaluations.append(evaluation)
    save_evaluations(evaluations)

    return {
        "success": True,
        "message": "Görev değerlendirmesi kaydedildi.",
        "evaluation": evaluation,
    }


def list_evaluations(agent_id=None, reviewer_agent_id=None):
    evaluations = load_evaluations()

    if agent_id is not None:
        evaluations = [
            item for item in evaluations
            if item.get("agent_id") == agent_id
        ]

    if reviewer_agent_id is not None:
        evaluations = [
            item for item in evaluations
            if item.get("reviewer_agent_id") == reviewer_agent_id
        ]

    return evaluations
