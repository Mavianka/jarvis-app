import ast
import json
import uuid
from datetime import datetime, timezone

from core.task_coordinator import (
    create_subtask,
    request_delegation,
    resolve_delegation,
)


def _now():
    return datetime.now(timezone.utc).isoformat()


def _id(prefix):
    return prefix + "_" + uuid.uuid4().hex


def _text(value, field):
    if not isinstance(value, str) or not value.strip():
        raise ValueError(f"Gecersiz alan: {field}")
    return value.strip()


def _json(value):
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


class OrganizationCore:
    """
    JARVIS bütünleşik organizasyon katmanı.

    Mevcut DataStore, EventBus ve TaskCoordinator üzerinde çalışır.
    Kritik evrim ve yetenek değişiklikleri kullanıcı onayı olmadan
    etkinleştirilmez.
    """

    def __init__(self, data_store, event_bus, agent_exists=None):
        self.store = data_store
        self.events = event_bus
        self.agent_exists = agent_exists
        self._initialize()

    def _initialize(self):
        statements = [
            """CREATE TABLE IF NOT EXISTS org_messages (
                id TEXT PRIMARY KEY,
                sender TEXT NOT NULL,
                recipient TEXT,
                team_id TEXT,
                session_id TEXT,
                content TEXT NOT NULL,
                metadata TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS org_teams (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                purpose TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS org_team_members (
                team_id TEXT NOT NULL,
                agent_id TEXT NOT NULL,
                role TEXT NOT NULL,
                joined_at TEXT NOT NULL,
                PRIMARY KEY (team_id, agent_id),
                FOREIGN KEY (team_id) REFERENCES org_teams(id)
            )""",
            """CREATE TABLE IF NOT EXISTS org_sessions (
                id TEXT PRIMARY KEY,
                title TEXT NOT NULL,
                purpose TEXT NOT NULL,
                team_id TEXT,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS org_knowledge (
                id TEXT PRIMARY KEY,
                owner TEXT NOT NULL,
                topic TEXT NOT NULL,
                content TEXT NOT NULL,
                evidence TEXT NOT NULL,
                confidence REAL NOT NULL,
                created_at TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS org_conflicts (
                id TEXT PRIMARY KEY,
                topic TEXT NOT NULL,
                positions TEXT NOT NULL,
                evidence TEXT NOT NULL,
                status TEXT NOT NULL,
                resolution TEXT,
                created_at TEXT NOT NULL,
                resolved_at TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS org_evaluations (
                id TEXT PRIMARY KEY,
                agent_id TEXT NOT NULL,
                scores TEXT NOT NULL,
                overall REAL NOT NULL,
                evaluator TEXT NOT NULL,
                created_at TEXT NOT NULL
            )""",
            """CREATE TABLE IF NOT EXISTS org_evolution (
                id TEXT PRIMARY KEY,
                action TEXT NOT NULL,
                target TEXT NOT NULL,
                rationale TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                approved_at TEXT
            )""",
            """CREATE TABLE IF NOT EXISTS org_capabilities (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                description TEXT NOT NULL,
                source_code TEXT NOT NULL,
                status TEXT NOT NULL,
                created_at TEXT NOT NULL,
                approved_at TEXT
            )""",
            "CREATE INDEX IF NOT EXISTS idx_org_messages_sender ON org_messages(sender)",
            "CREATE INDEX IF NOT EXISTS idx_org_messages_recipient ON org_messages(recipient)",
            "CREATE INDEX IF NOT EXISTS idx_org_knowledge_topic ON org_knowledge(topic)",
            "CREATE INDEX IF NOT EXISTS idx_org_evaluations_agent ON org_evaluations(agent_id)",
        ]
        with self.store.transaction() as connection:
            for statement in statements:
                connection.execute(statement)

    def _agent(self, agent_id):
        agent_id = _text(agent_id, "agent_id")
        if self.agent_exists is not None and not self.agent_exists(agent_id):
            raise ValueError("Ajan kayitli degil.")
        return agent_id

    def _emit(self, event_type, payload):
        return self.events.publish(
            event_type=event_type,
            source="organization_core",
            payload=payload,
        )

    # 1. Ajanlar arasi mesajlasma

    def send_message(self, sender, content, recipient=None,
                     team_id=None, session_id=None, metadata=None):
        sender = self._agent(sender)
        content = _text(content, "content")
        if recipient is not None:
            recipient = self._agent(recipient)
        if metadata is None:
            metadata = {}
        if not isinstance(metadata, dict):
            raise TypeError("metadata sozluk olmalidir.")

        message_id = _id("msg")
        with self.store.transaction() as connection:
            connection.execute(
                """INSERT INTO org_messages
                (id, sender, recipient, team_id, session_id,
                 content, metadata, created_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (message_id, sender, recipient, team_id, session_id,
                 content, _json(metadata), _now()),
            )
        self._emit("agent.message.created", {
            "message_id": message_id,
            "sender": sender,
            "recipient": recipient,
            "team_id": team_id,
            "session_id": session_id,
        })
        return message_id

    def read_messages(self, agent_id, limit=100):
        agent_id = self._agent(agent_id)
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit pozitif tam sayi olmalidir.")
        with self.store.transaction() as connection:
            rows = connection.execute(
                """SELECT * FROM org_messages
                WHERE recipient = ? OR team_id IN (
                    SELECT team_id FROM org_team_members WHERE agent_id = ?
                )
                ORDER BY created_at DESC LIMIT ?""",
                (agent_id, agent_id, limit),
            ).fetchall()
        return [dict(row) for row in rows]

    # 2-3. Dinamik ekipler ve ortak calisma

    def create_team(self, name, purpose, creator):
        name = _text(name, "name")
        purpose = _text(purpose, "purpose")
        creator = self._agent(creator)
        team_id = _id("team")
        with self.store.transaction() as connection:
            connection.execute(
                "INSERT INTO org_teams VALUES (?, ?, ?, ?, ?)",
                (team_id, name, purpose, "active", _now()),
            )
            connection.execute(
                "INSERT INTO org_team_members VALUES (?, ?, ?, ?)",
                (team_id, creator, "coordinator", _now()),
            )
        self._emit("team.created", {"team_id": team_id, "creator": creator})
        return team_id

    def add_team_member(self, team_id, agent_id, role="member"):
        team_id = _text(team_id, "team_id")
        agent_id = self._agent(agent_id)
        role = _text(role, "role")
        with self.store.transaction() as connection:
            team = connection.execute(
                "SELECT status FROM org_teams WHERE id = ?", (team_id,)
            ).fetchone()
            if team is None or team["status"] != "active":
                raise ValueError("Aktif ekip bulunamadi.")
            connection.execute(
                """INSERT INTO org_team_members
                VALUES (?, ?, ?, ?)""",
                (team_id, agent_id, role, _now()),
            )
        self._emit("team.member_added", {
            "team_id": team_id, "agent_id": agent_id
        })
        return True

    def create_research_session(self, title, purpose, team_id=None):
        title = _text(title, "title")
        purpose = _text(purpose, "purpose")
        session_id = _id("session")
        with self.store.transaction() as connection:
            connection.execute(
                "INSERT INTO org_sessions VALUES (?, ?, ?, ?, ?, ?)",
                (session_id, title, purpose, team_id, "active", _now()),
            )
        self._emit("research.session_created", {"session_id": session_id})
        return session_id

    # 4. Ortak hafiza ve kanit kayitlari

    def store_knowledge(self, owner, topic, content,
                        evidence=None, confidence=1.0):
        owner = self._agent(owner)
        topic = _text(topic, "topic")
        content = _text(content, "content")
        if evidence is None:
            evidence = []
        if not isinstance(evidence, list):
            raise TypeError("evidence liste olmalidir.")
        if isinstance(confidence, bool) or not isinstance(confidence, (int, float)):
            raise ValueError("Gecersiz confidence.")
        if not 0 <= confidence <= 1:
            raise ValueError("confidence 0 ile 1 arasinda olmalidir.")

        knowledge_id = _id("knowledge")
        with self.store.transaction() as connection:
            connection.execute(
                "INSERT INTO org_knowledge VALUES (?, ?, ?, ?, ?, ?, ?)",
                (knowledge_id, owner, topic, content,
                 _json(evidence), float(confidence), _now()),
            )
        self._emit("knowledge.created", {"knowledge_id": knowledge_id})
        return knowledge_id

    def search_knowledge(self, topic, limit=50):
        topic = _text(topic, "topic")
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("limit pozitif tam sayi olmalidir.")
        with self.store.transaction() as connection:
            rows = connection.execute(
                """SELECT * FROM org_knowledge
                WHERE topic LIKE ? ORDER BY created_at DESC LIMIT ?""",
                ("%" + topic + "%", limit),
            ).fetchall()
        return [dict(row) for row in rows]

    # 5. Mevcut gorev koordinasyonuyla entegrasyon

    def create_subtask(self, *args, **kwargs):
        kwargs["data_store"] = self.store
        return create_subtask(*args, **kwargs)

    def request_delegation(self, *args, **kwargs):
        kwargs["data_store"] = self.store
        return request_delegation(*args, **kwargs)

    def resolve_delegation(self, *args, **kwargs):
        kwargs["data_store"] = self.store
        return resolve_delegation(*args, **kwargs)

    # 6. Catisma kaydi ve cozum

    def record_conflict(self, topic, positions, evidence=None):
        topic = _text(topic, "topic")
        if not isinstance(positions, list) or len(positions) < 2:
            raise ValueError("En az iki farkli gorus gerekli.")
        if evidence is None:
            evidence = []
        if not isinstance(evidence, list):
            raise TypeError("evidence liste olmalidir.")

        conflict_id = _id("conflict")
        with self.store.transaction() as connection:
            connection.execute(
                """INSERT INTO org_conflicts
                VALUES (?, ?, ?, ?, ?, ?, ?, ?)""",
                (conflict_id, topic, _json(positions), _json(evidence),
                 "open", None, _now(), None),
            )
        self._emit("conflict.recorded", {"conflict_id": conflict_id})
        return conflict_id

    def resolve_conflict(self, conflict_id, resolution, evidence=None):
        conflict_id = _text(conflict_id, "conflict_id")
        resolution = _text(resolution, "resolution")
        if evidence is None:
            evidence = []
        if not isinstance(evidence, list):
            raise TypeError("evidence liste olmalidir.")
        with self.store.transaction() as connection:
            result = connection.execute(
                """UPDATE org_conflicts
                SET status = 'resolved', resolution = ?, evidence = ?,
                    resolved_at = ?
                WHERE id = ? AND status = 'open'""",
                (resolution, _json(evidence), _now(), conflict_id),
            )
            if result.rowcount != 1:
                raise ValueError("Acik catisma bulunamadi.")
        self._emit("conflict.resolved", {"conflict_id": conflict_id})
        return True

    # 7. Performans degerlendirmesi

    def evaluate_agent(self, agent_id, scores, evaluator):
        agent_id = self._agent(agent_id)
        evaluator = self._agent(evaluator)
        if not isinstance(scores, dict) or not scores:
            raise ValueError("Degerlendirme puanlari gerekli.")
        values = list(scores.values())
        if any(isinstance(v, bool) or not isinstance(v, (int, float))
               or not 0 <= v <= 100 for v in values):
            raise ValueError("Puanlar 0-100 arasinda olmali.")
        overall = sum(values) / len(values)
        evaluation_id = _id("evaluation")
        with self.store.transaction() as connection:
            connection.execute(
                "INSERT INTO org_evaluations VALUES (?, ?, ?, ?, ?, ?)",
                (evaluation_id, agent_id, _json(scores),
                 overall, evaluator, _now()),
            )
        self._emit("agent.evaluated", {
            "agent_id": agent_id,
            "evaluation_id": evaluation_id,
            "overall": overall,
        })
        return {"evaluation_id": evaluation_id, "overall": overall}

    # 8. Ekolojik evrim: oneriler kaydedilir, otomatik tasfiye yoktur.

    def propose_evolution(self, action, target, rationale):
        if action not in ("create", "merge", "split", "retire", "develop"):
            raise ValueError("Desteklenmeyen evrim eylemi.")
        target = _text(target, "target")
        rationale = _text(rationale, "rationale")
        proposal_id = _id("evolution")
        with self.store.transaction() as connection:
            connection.execute(
                "INSERT INTO org_evolution VALUES (?, ?, ?, ?, ?, ?, ?)",
                (proposal_id, action, target, rationale,
                 "pending_approval", _now(), None),
            )
        self._emit("evolution.proposed", {"proposal_id": proposal_id})
        return proposal_id

    def approve_evolution(self, proposal_id, approved=False):
        if approved is not True:
            raise PermissionError("Kullanici onayi gerekli.")
        proposal_id = _text(proposal_id, "proposal_id")
        with self.store.transaction() as connection:
            result = connection.execute(
                """UPDATE org_evolution
                SET status = 'approved', approved_at = ?
                WHERE id = ? AND status = 'pending_approval'""",
                (_now(), proposal_id),
            )
            if result.rowcount != 1:
                raise ValueError("Bekleyen evrim onerisi bulunamadi.")
        self._emit("evolution.approved", {"proposal_id": proposal_id})
        return True

    # 9-10. Yetenek laboratuvari: kod calistirilmaz, onayli oneride tutulur.

    def submit_capability(self, name, description, source_code):
        name = _text(name, "name")
        description = _text(description, "description")
        source_code = _text(source_code, "source_code")
        ast.parse(source_code)
        capability_id = _id("capability")
        with self.store.transaction() as connection:
            connection.execute(
                "INSERT INTO org_capabilities VALUES (?, ?, ?, ?, ?, ?, ?)",
                (capability_id, name, description, source_code,
                 "pending_review", _now(), None),
            )
        self._emit("capability.submitted", {"capability_id": capability_id})
        return capability_id

    def approve_capability(self, capability_id, approved=False):
        if approved is not True:
            raise PermissionError("Kullanici onayi zaruridir.")
        capability_id = _text(capability_id, "capability_id")
        with self.store.transaction() as connection:
            result = connection.execute(
                """UPDATE org_capabilities
                SET status = 'approved', approved_at = ?
                WHERE id = ? AND status = 'pending_review'""",
                (_now(), capability_id),
            )
            if result.rowcount != 1:
                raise ValueError("Inceleme bekleyen yetenek bulunamadi.")
        self._emit("capability.approved", {"capability_id": capability_id})
        return True
