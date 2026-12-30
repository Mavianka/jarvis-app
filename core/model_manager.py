"""JARVIS - Adaptive Multi-Model Manager."""

import os
import json
import time
import uuid
from datetime import datetime, timezone

from model_gateway import (
    DEFAULT_MODELS,
    available_providers,
)


class ModelManager:
    def __init__(self, store=None, events=None):
        self.store = store
        self.events = events
        self.default_provider = os.getenv(
            "JARVIS_DEFAULT_PROVIDER", "gemini"
        ).lower()

        self.fallbacks = [
            item.strip().lower()
            for item in os.getenv(
                "JARVIS_MODEL_FALLBACKS",
                "gemini,openai,anthropic,local",
            ).split(",")
            if item.strip()
        ]

        self._initialize()

    def _initialize(self):
        if not self.store:
            return

        with self.store.transaction() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS model_usage (
                    usage_id TEXT PRIMARY KEY,
                    agent_id TEXT,
                    specialty TEXT,
                    task_id TEXT,
                    provider TEXT NOT NULL,
                    model TEXT NOT NULL,
                    complexity INTEGER,
                    duration REAL,
                    success INTEGER NOT NULL,
                    fallback_used INTEGER DEFAULT 0,
                    error TEXT,
                    created_at TEXT NOT NULL
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS
                idx_model_usage_provider
                ON model_usage(provider, created_at)
            """)

    def _publish(self, event_type, payload):
        if self.events:
            try:
                self.events.publish(
                    event_type,
                    "model_manager",
                    payload,
                )
            except Exception:
                pass

    def _text(self, value):
        if isinstance(value, dict):
            return " ".join(
                str(v) for v in value.values()
                if isinstance(v, (str, int, float))
            )
        return str(value or "")

    def assess_complexity(self, task):
        text = self._text(task).lower()
        score = 20

        score += min(len(text) // 250, 20)

        complex_terms = (
            "architecture", "research", "scientific",
            "engineering", "optimization", "analysis",
            "simulation", "design", "integration",
            "algorithm", "mathematical", "multi-agent",
        )

        for term in complex_terms:
            if term in text:
                score += 5

        simple_terms = (
            "summarize", "format", "translate",
            "classify", "short answer",
        )

        for term in simple_terms:
            if term in text:
                score -= 3

        return max(1, min(100, score))

    def _agent_info(self, agent):
        if isinstance(agent, dict):
            return {
                "id": agent.get("id"),
                "specialty": agent.get("specialty", ""),
                "capabilities": agent.get("capabilities", []),
            }

        return {
            "id": getattr(agent, "id", None),
            "specialty": getattr(agent, "specialty", ""),
            "capabilities": getattr(agent, "capabilities", []),
        }

    def select(self, task, agent=None,
               provider=None, model=None):
        agent_info = self._agent_info(agent)
        complexity = self.assess_complexity(task)

        available = available_providers()

        preferred = (
            provider or self.default_provider
        ).lower()

        if preferred not in available:
            preferred = next(
                (p for p in self.fallbacks if p in available),
                None,
            )

        if not preferred:
            raise RuntimeError(
                "Kullanilabilir model saglayicisi bulunamadi."
            )

        chain = [preferred]

        for item in self.fallbacks:
            if item in available and item not in chain:
                chain.append(item)

        selected_model = (
            model
            or os.getenv(
                preferred.upper() + "_MODEL"
            )
            or DEFAULT_MODELS.get(preferred)
        )

        decision = {
            "provider": preferred,
            "model": selected_model,
            "fallbacks": chain[1:],
            "complexity": complexity,
            "agent_id": agent_info["id"],
            "specialty": agent_info["specialty"],
            "reason": (
                "Ajan uzmanligi, gorev karmasikligi "
                "ve saglayici tercihleri degerlendirildi."
            ),
        }

        self._publish("model.selected", decision)

        return decision

    def record_result(self, decision, task_id=None,
                      duration=0, success=True,
                      fallback_used=False, error=None):

        agent_id = decision.get("agent_id")
        specialty = decision.get("specialty", "")
        provider = decision.get("provider", "unknown")
        model = decision.get("model", "unknown")

        if self.store:
            with self.store.transaction() as conn:
                conn.execute("""
                    INSERT INTO model_usage (
                        usage_id, agent_id, specialty,
                        task_id, provider, model,
                        complexity, duration, success,
                        fallback_used, error, created_at
                    )
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                """, (
                    str(uuid.uuid4()),
                    agent_id,
                    specialty,
                    task_id,
                    provider,
                    model,
                    decision.get("complexity", 0),
                    max(0, float(duration)),
                    int(bool(success)),
                    int(bool(fallback_used)),
                    str(error)[:1000] if error else None,
                    datetime.now(timezone.utc).isoformat(),
                ))

        event = {
            "agent_id": agent_id,
            "task_id": task_id,
            "provider": provider,
            "model": model,
            "success": bool(success),
            "fallback_used": bool(fallback_used),
            "duration": duration,
        }

        self._publish(
            "model.completed" if success else "model.failed",
            event,
        )

    def statistics(self):
        if not self.store:
            return {}

        with self.store.transaction() as conn:
            rows = conn.execute("""
                SELECT
                    provider,
                    COUNT(*) AS total,
                    SUM(success) AS successful,
                    SUM(fallback_used) AS fallbacks,
                    AVG(duration) AS avg_duration
                FROM model_usage
                GROUP BY provider
                ORDER BY total DESC
            """).fetchall()

        return {
            row["provider"]: {
                "total": row["total"],
                "successful": row["successful"] or 0,
                "fallbacks": row["fallbacks"] or 0,
                "avg_duration": round(
                    row["avg_duration"] or 0, 3
                ),
            }
            for row in rows
        }

    def status(self):
        return {
            "default_provider": self.default_provider,
            "fallback_chain": self.fallbacks,
            "available_providers": available_providers(),
            "statistics": self.statistics(),
        }
