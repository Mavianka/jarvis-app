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


def evaluate_task(task_id, scores, strengths=None, weaknesses=None, notes=""):
    """
    Tamamlanmış görevi beş ölçütte değerlendirir.
    Her ölçüt 0-100 arasında puanlanır.
    """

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

    if strengths is not None and not isinstance(strengths, list):
        return {"success": False, "message": "Güçlü yönler liste olmalıdır."}

    if weaknesses is not None and not isinstance(weaknesses, list):
        return {"success": False, "message": "Zayıf yönler liste olmalıdır."}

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


def list_evaluations(agent_id=None):
    evaluations = load_evaluations()

    if agent_id is None:
        return evaluations

    return [
        item for item in evaluations
        if item.get("agent_id") == agent_id
    ]
