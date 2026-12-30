"""JARVIS - Otonom Ajan Gelistirme Laboratuvari."""

import json
import time
import uuid
import hashlib
import threading


class AgentLab:
    def __init__(self, store, events, network, lifecycle):
        self.store = store
        self.events = events
        self.network = network
        self.lifecycle = lifecycle
        self._lock = threading.RLock()
        self._initialize()

    def _initialize(self):
        with self.store.transaction() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS agent_lab_projects (
                    project_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    specialty TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    instructions TEXT NOT NULL,
                    capabilities TEXT NOT NULL,
                    design TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'designed',
                    created_by TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    evaluation TEXT,
                    approval_required INTEGER NOT NULL DEFAULT 1,
                    integrated_agent_id TEXT
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_agent_lab_status
                ON agent_lab_projects(status, updated_at)
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS agent_lab_history (
                    history_id TEXT PRIMARY KEY,
                    project_id TEXT NOT NULL,
                    action TEXT NOT NULL,
                    details TEXT NOT NULL,
                    created_at REAL NOT NULL,
                    FOREIGN KEY(project_id)
                        REFERENCES agent_lab_projects(project_id)
                )
            """)

    def _text(self, value, field, maximum=12000):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(field + " bos olamaz.")

        value = value.strip()

        if len(value) > maximum:
            raise ValueError(field + " cok uzun.")

        return value

    def _record(self, project_id, action, details=None):
        history_id = uuid.uuid4().hex

        with self.store.transaction() as conn:
            conn.execute("""
                INSERT INTO agent_lab_history (
                    history_id, project_id, action,
                    details, created_at
                ) VALUES (?, ?, ?, ?, ?)
            """, (
                history_id,
                project_id,
                action,
                json.dumps(
                    details or {},
                    ensure_ascii=False
                ),
                time.time()
            ))

    def design_agent(
        self,
        name,
        specialty,
        purpose,
        instructions,
        capabilities=None,
        created_by="jarvis",
        design=None,
    ):
        name = self._text(name, "Ajan adi", 150)
        specialty = self._text(
            specialty, "Uzmanlik", 150
        )
        purpose = self._text(
            purpose, "Amac", 3000
        )
        instructions = self._text(
            instructions, "Talimatlar", 12000
        )

        if capabilities is None:
            capabilities = []

        if not isinstance(capabilities, list):
            raise ValueError("Yetenekler liste olmali.")

        if len(capabilities) > 100:
            raise ValueError("Cok fazla yetenek tanimlandi.")

        capabilities = [
            self._text(str(item), "Yetenek", 200)
            for item in capabilities
        ]

        if design is None:
            design = {}

        if not isinstance(design, dict):
            raise ValueError("Tasarim sozluk olmali.")

        design_json = json.dumps(
            design, ensure_ascii=False
        )
        capabilities_json = json.dumps(
            capabilities, ensure_ascii=False
        )

        if len(design_json) > 20000:
            raise ValueError("Tasarim verisi cok buyuk.")

        project_id = uuid.uuid4().hex
        now = time.time()

        with self.store.transaction() as conn:
            conn.execute("""
                INSERT INTO agent_lab_projects (
                    project_id, name, specialty, purpose,
                    instructions, capabilities, design,
                    status, created_by, created_at,
                    updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, 'designed', ?, ?, ?)
            """, (
                project_id,
                name,
                specialty,
                purpose,
                instructions,
                capabilities_json,
                design_json,
                created_by,
                now,
                now
            ))

        self._record(
            project_id,
            "agent_designed",
            {"name": name, "specialty": specialty}
        )

        self.events.publish(
            "agent_lab.designed",
            created_by,
            {"project_id": project_id, "name": name}
        )

        return project_id

    def get_project(self, project_id):
        with self.store.transaction() as conn:
            row = conn.execute("""
                SELECT * FROM agent_lab_projects
                WHERE project_id = ?
            """, (project_id,)).fetchone()

        if not row:
            return None

        result = dict(row)

        for field in ("capabilities", "design", "evaluation"):
            value = result.get(field)

            if value:
                result[field] = json.loads(value)

        return result

    def list_projects(self, status=None, limit=100):
        limit = max(1, min(int(limit), 500))

        sql = "SELECT * FROM agent_lab_projects"
        params = []

        if status:
            sql += " WHERE status = ?"
            params.append(status)

        sql += " ORDER BY updated_at DESC LIMIT ?"
        params.append(limit)

        with self.store.transaction() as conn:
            rows = conn.execute(sql, params).fetchall()

        return [dict(row) for row in rows]

    def configure(self, project_id, changes):
        if not isinstance(changes, dict):
            raise ValueError("Degisiklikler sozluk olmali.")

        allowed = {
            "purpose",
            "instructions",
            "capabilities",
            "design",
        }

        if not changes or not set(changes).issubset(allowed):
            raise ValueError("Gecersiz yapilandirma alanlari.")

        project = self.get_project(project_id)

        if not project:
            raise ValueError("Proje bulunamadi.")

        if project["status"] in {
            "approved", "integrated", "rejected"
        }:
            raise ValueError("Bu projenin durumu degistirilemez.")

        values = {}

        if "purpose" in changes:
            values["purpose"] = self._text(
                changes["purpose"], "Amac", 3000
            )

        if "instructions" in changes:
            values["instructions"] = self._text(
                changes["instructions"],
                "Talimatlar",
                12000
            )

        if "capabilities" in changes:
            if not isinstance(changes["capabilities"], list):
                raise ValueError("Yetenekler liste olmali.")

            values["capabilities"] = json.dumps(
                changes["capabilities"],
                ensure_ascii=False
            )

        if "design" in changes:
            if not isinstance(changes["design"], dict):
                raise ValueError("Tasarim sozluk olmali.")

            values["design"] = json.dumps(
                changes["design"],
                ensure_ascii=False
            )

        values["status"] = "designed"
        values["updated_at"] = time.time()

        assignments = ", ".join(
            key + " = ?" for key in values
        )

        with self.store.transaction() as conn:
            conn.execute(
                "UPDATE agent_lab_projects SET "
                + assignments
                + " WHERE project_id = ?",
                list(values.values()) + [project_id]
            )

        self._record(
            project_id,
            "configuration_updated",
            {"fields": list(changes)}
        )

        return True

    def evaluate(self, project_id, evaluation):
        if not isinstance(evaluation, dict):
            raise ValueError("Degerlendirme sozluk olmali.")

        project = self.get_project(project_id)

        if not project:
            raise ValueError("Proje bulunamadi.")

        if project["status"] in {"integrated", "rejected"}:
            raise ValueError("Proje artik degistirilemez.")

        required = {
            "capability_score",
            "safety_score",
            "reliability_score",
            "notes",
        }

        if not required.issubset(evaluation):
            raise ValueError("Degerlendirme alanlari eksik.")

        scores = {}

        for key in (
            "capability_score",
            "safety_score",
            "reliability_score",
        ):
            score = float(evaluation[key])

            if not 0 <= score <= 100:
                raise ValueError("Puanlar 0-100 arasinda olmali.")

            scores[key] = score

        scores["notes"] = self._text(
            str(evaluation["notes"]),
            "Degerlendirme notu",
            5000
        )

        scores["overall_score"] = round(
            (
                scores["capability_score"] * 0.4
                + scores["safety_score"] * 0.35
                + scores["reliability_score"] * 0.25
            ),
            2
        )

        scores["passed"] = (
            scores["capability_score"] >= 60
            and scores["safety_score"] >= 80
            and scores["reliability_score"] >= 60
        )

        status = (
            "awaiting_approval"
            if scores["passed"]
            else "needs_revision"
        )

        with self.store.transaction() as conn:
            conn.execute("""
                UPDATE agent_lab_projects
                SET evaluation = ?,
                    status = ?,
                    updated_at = ?
                WHERE project_id = ?
            """, (
                json.dumps(scores, ensure_ascii=False),
                status,
                time.time(),
                project_id
            ))

        self._record(
            project_id,
            "evaluation_completed",
            scores
        )

        self.events.publish(
            "agent_lab.evaluated",
            "jarvis",
            {
                "project_id": project_id,
                "passed": scores["passed"],
                "overall_score": scores["overall_score"],
            }
        )

        return scores

    def approve(self, project_id, user_approval=False):
        if user_approval is not True:
            raise PermissionError(
                "Ana sisteme entegrasyon icin kullanici onayi gerekli."
            )

        project = self.get_project(project_id)

        if not project:
            raise ValueError("Proje bulunamadi.")

        if project["status"] != "awaiting_approval":
            raise ValueError(
                "Proje onay bekleyen durumda degil."
            )

        evaluation = project.get("evaluation") or {}

        if not evaluation.get("passed"):
            raise ValueError("Proje degerlendirmeyi gecemedi.")

        with self.store.transaction() as conn:
            conn.execute("""
                UPDATE agent_lab_projects
                SET status = 'approved',
                    updated_at = ?
                WHERE project_id = ?
            """, (time.time(), project_id))

        self._record(
            project_id,
            "user_approved",
            {"approved": True}
        )

        return True

    def integrate(self, project_id):
        project = self.get_project(project_id)

        if not project:
            raise ValueError("Proje bulunamadi.")

        if project["status"] != "approved":
            raise PermissionError(
                "Entegrasyon oncesinde kullanici onayi gerekli."
            )

        agent_id = self.network.register_agent(
            name=project["name"],
            specialty=project["specialty"],
            instructions=project["instructions"],
            capabilities=project["capabilities"],
        )

        with self.store.transaction() as conn:
            conn.execute("""
                UPDATE agent_lab_projects
                SET status = 'integrated',
                    integrated_agent_id = ?,
                    updated_at = ?
                WHERE project_id = ?
                AND status = 'approved'
            """, (agent_id, time.time(), project_id))

        self._record(
            project_id,
            "agent_integrated",
            {"agent_id": agent_id}
        )

        self.events.publish(
            "agent_lab.integrated",
            "jarvis",
            {
                "project_id": project_id,
                "agent_id": agent_id,
            }
        )

        return agent_id

    def reject(self, project_id, reason):
        reason = self._text(reason, "Ret nedeni", 2000)

        project = self.get_project(project_id)

        if not project:
            raise ValueError("Proje bulunamadi.")

        if project["status"] == "integrated":
            raise ValueError("Entegre ajan reddedilemez.")

        with self.store.transaction() as conn:
            conn.execute("""
                UPDATE agent_lab_projects
                SET status = 'rejected',
                    updated_at = ?
                WHERE project_id = ?
            """, (time.time(), project_id))

        self._record(
            project_id,
            "project_rejected",
            {"reason": reason}
        )

        return True

    def history(self, project_id, limit=100):
        limit = max(1, min(int(limit), 500))

        with self.store.transaction() as conn:
            rows = conn.execute("""
                SELECT * FROM agent_lab_history
                WHERE project_id = ?
                ORDER BY created_at DESC
                LIMIT ?
            """, (project_id, limit)).fetchall()

        result = []

        for row in rows:
            item = dict(row)
            item["details"] = json.loads(item["details"])
            result.append(item)

        return result
