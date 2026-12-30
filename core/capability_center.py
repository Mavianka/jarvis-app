"""JARVIS - Yetenek ve Arac Gelistirme Merkezi."""

import json
import time
import uuid
import hashlib
import threading


class CapabilityCenter:
    def __init__(self, store, events, network=None):
        self.store = store
        self.events = events
        self.network = network
        self._lock = threading.RLock()
        self._initialize()

    def _initialize(self):
        with self.store.transaction() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS capabilities (
                    capability_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    category TEXT NOT NULL,
                    description TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'draft',
                    current_version INTEGER NOT NULL DEFAULT 0,
                    created_by TEXT,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    metadata TEXT NOT NULL DEFAULT '{}'
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS capability_versions (
                    version_id TEXT PRIMARY KEY,
                    capability_id TEXT NOT NULL,
                    version_number INTEGER NOT NULL,
                    source_code TEXT NOT NULL,
                    content_hash TEXT NOT NULL,
                    change_notes TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'draft',
                    created_at REAL NOT NULL,
                    approved_at REAL,
                    approved_by TEXT,
                    UNIQUE(capability_id, version_number),
                    FOREIGN KEY(capability_id)
                        REFERENCES capabilities(capability_id)
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS capability_assignments (
                    capability_id TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    assigned_at REAL NOT NULL,
                    assigned_by TEXT,
                    status TEXT NOT NULL DEFAULT 'active',
                    PRIMARY KEY(capability_id, agent_id),
                    FOREIGN KEY(capability_id)
                        REFERENCES capabilities(capability_id)
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_capability_status
                ON capabilities(status, category)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_capability_versions
                ON capability_versions(capability_id, version_number)
            """)

    def _text(self, value, field, maximum=10000):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(field + " bos olamaz.")

        value = value.strip()

        if len(value) > maximum:
            raise ValueError(field + " cok uzun.")

        return value

    def _record_event(self, event_type, payload):
        self.events.publish(
            event_type,
            "capability_center",
            payload,
        )

    def create(
        self,
        name,
        category,
        description,
        created_by="jarvis",
        metadata=None,
    ):
        name = self._text(name, "Yetenek adi", 150)
        category = self._text(category, "Kategori", 100)
        description = self._text(
            description, "Aciklama", 3000
        )

        if metadata is None:
            metadata = {}

        if not isinstance(metadata, dict):
            raise ValueError("Metadata sozluk olmali.")

        metadata_json = json.dumps(
            metadata,
            ensure_ascii=False,
        )

        if len(metadata_json) > 20000:
            raise ValueError("Metadata cok buyuk.")

        capability_id = uuid.uuid4().hex
        now = time.time()

        with self.store.transaction() as conn:
            conn.execute("""
                INSERT INTO capabilities (
                    capability_id, name, category,
                    description, status, current_version,
                    created_by, created_at, updated_at,
                    metadata
                ) VALUES (?, ?, ?, ?, 'draft', 0, ?, ?, ?, ?)
            """, (
                capability_id,
                name,
                category,
                description,
                created_by,
                now,
                now,
                metadata_json,
            ))

        self._record_event(
            "capability.created",
            {
                "capability_id": capability_id,
                "name": name,
                "category": category,
            },
        )

        return capability_id

    def add_version(
        self,
        capability_id,
        source_code,
        change_notes,
    ):
        source_code = self._text(
            source_code,
            "Kaynak kod",
            500000,
        )

        change_notes = self._text(
            change_notes,
            "Degisiklik notu",
            3000,
        )

        content_hash = hashlib.sha256(
            source_code.encode("utf-8")
        ).hexdigest()

        version_id = uuid.uuid4().hex
        now = time.time()

        with self.store.transaction() as conn:
            capability = conn.execute("""
                SELECT status, current_version
                FROM capabilities
                WHERE capability_id = ?
            """, (capability_id,)).fetchone()

            if not capability:
                raise ValueError("Yetenek bulunamadi.")

            if capability["status"] == "retired":
                raise ValueError("Emekli yetenek degistirilemez.")

            version_number = capability["current_version"] + 1

            conn.execute("""
                INSERT INTO capability_versions (
                    version_id, capability_id,
                    version_number, source_code,
                    content_hash, change_notes,
                    status, created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'draft', ?)
            """, (
                version_id,
                capability_id,
                version_number,
                source_code,
                content_hash,
                change_notes,
                now,
            ))

            conn.execute("""
                UPDATE capabilities
                SET current_version = ?,
                    updated_at = ?,
                    status = 'draft'
                WHERE capability_id = ?
            """, (
                version_number,
                now,
                capability_id,
            ))

        self._record_event(
            "capability.version_created",
            {
                "capability_id": capability_id,
                "version": version_number,
                "version_id": version_id,
                "hash": content_hash,
            },
        )

        return version_id

    def get(self, capability_id):
        with self.store.transaction() as conn:
            row = conn.execute("""
                SELECT * FROM capabilities
                WHERE capability_id = ?
            """, (capability_id,)).fetchone()

        if not row:
            return None

        result = dict(row)
        result["metadata"] = json.loads(
            result.get("metadata") or "{}"
        )

        return result

    def get_version(self, version_id):
        with self.store.transaction() as conn:
            row = conn.execute("""
                SELECT * FROM capability_versions
                WHERE version_id = ?
            """, (version_id,)).fetchone()

        return dict(row) if row else None

    def versions(self, capability_id, limit=50):
        limit = max(1, min(int(limit), 200))

        with self.store.transaction() as conn:
            rows = conn.execute("""
                SELECT version_id, version_number,
                       content_hash, change_notes,
                       status, created_at, approved_at,
                       approved_by
                FROM capability_versions
                WHERE capability_id = ?
                ORDER BY version_number DESC
                LIMIT ?
            """, (capability_id, limit)).fetchall()

        return [dict(row) for row in rows]

    def approve_version(
        self,
        version_id,
        user_approval=False,
        reviewer="user",
    ):
        if user_approval is not True:
            raise PermissionError(
                "Surum onayi icin kullanici izni gerekli."
            )

        now = time.time()

        with self.store.transaction() as conn:
            version = conn.execute("""
                SELECT capability_id, version_number, status
                FROM capability_versions
                WHERE version_id = ?
            """, (version_id,)).fetchone()

            if not version:
                raise ValueError("Surum bulunamadi.")

            if version["status"] != "draft":
                raise ValueError("Surum taslak durumda degil.")

            capability = conn.execute("""
                SELECT current_version, status
                FROM capabilities
                WHERE capability_id = ?
            """, (version["capability_id"],)).fetchone()

            if capability["status"] == "retired":
                raise ValueError("Yetenek emekli edilmis.")

            if capability["current_version"] != version["version_number"]:
                raise ValueError(
                    "Yalnizca guncel surum onaylanabilir."
                )

            conn.execute("""
                UPDATE capability_versions
                SET status = 'approved',
                    approved_at = ?,
                    approved_by = ?
                WHERE version_id = ?
            """, (
                now,
                str(reviewer)[:150],
                version_id,
            ))

            conn.execute("""
                UPDATE capabilities
                SET status = 'approved',
                    updated_at = ?
                WHERE capability_id = ?
            """, (
                now,
                version["capability_id"],
            ))

        self._record_event(
            "capability.version_approved",
            {
                "version_id": version_id,
                "capability_id": version["capability_id"],
            },
        )

        return True

    def rollback(self, capability_id, version_number):
        with self.store.transaction() as conn:
            capability = conn.execute("""
                SELECT status FROM capabilities
                WHERE capability_id = ?
            """, (capability_id,)).fetchone()

            if not capability:
                raise ValueError("Yetenek bulunamadi.")

            if capability["status"] == "retired":
                raise ValueError("Emekli yetenek degistirilemez.")

            previous = conn.execute("""
                SELECT source_code
                FROM capability_versions
                WHERE capability_id = ?
                AND version_number = ?
                AND status = 'approved'
            """, (
                capability_id,
                int(version_number),
            )).fetchone()

        if not previous:
            raise ValueError(
                "Geri donulecek onayli surum bulunamadi."
            )

        return self.add_version(
            capability_id,
            previous["source_code"],
            "Onceki onayli surume geri donus.",
        )

    def assign_to_agent(
        self,
        capability_id,
        agent_id,
        assigned_by="user",
    ):
        if not self.network:
            raise RuntimeError("Ajan agi bagli degil.")

        if not self.network.agent_exists(agent_id):
            raise ValueError("Ajan bulunamadi.")

        capability = self.get(capability_id)

        if not capability or capability["status"] != "approved":
            raise ValueError("Onayli yetenek bulunamadi.")

        now = time.time()

        with self.store.transaction() as conn:
            conn.execute("""
                INSERT INTO capability_assignments (
                    capability_id, agent_id,
                    assigned_at, assigned_by, status
                ) VALUES (?, ?, ?, ?, 'active')
                ON CONFLICT(capability_id, agent_id)
                DO UPDATE SET
                    assigned_at = excluded.assigned_at,
                    assigned_by = excluded.assigned_by,
                    status = 'active'
            """, (
                capability_id,
                agent_id,
                now,
                assigned_by,
            ))

        self._record_event(
            "capability.assigned",
            {
                "capability_id": capability_id,
                "agent_id": agent_id,
            },
        )

        return True

    def unassign_from_agent(self, capability_id, agent_id):
        with self.store.transaction() as conn:
            cursor = conn.execute("""
                UPDATE capability_assignments
                SET status = 'inactive'
                WHERE capability_id = ?
                AND agent_id = ?
                AND status = 'active'
            """, (capability_id, agent_id))

        if cursor.rowcount:
            self._record_event(
                "capability.unassigned",
                {
                    "capability_id": capability_id,
                    "agent_id": agent_id,
                },
            )

        return cursor.rowcount > 0

    def assignments(self, capability_id):
        with self.store.transaction() as conn:
            rows = conn.execute("""
                SELECT ca.agent_id, ca.assigned_at,
                       ca.assigned_by, a.name,
                       a.specialty
                FROM capability_assignments ca
                LEFT JOIN agents a ON a.id = ca.agent_id
                WHERE ca.capability_id = ?
                AND ca.status = 'active'
            """, (capability_id,)).fetchall()

        return [dict(row) for row in rows]

    def retire(self, capability_id, user_approval=False):
        if user_approval is not True:
            raise PermissionError(
                "Yetenegi emekli etmek icin kullanici onayi gerekli."
            )

        with self.store.transaction() as conn:
            cursor = conn.execute("""
                UPDATE capabilities
                SET status = 'retired',
                    updated_at = ?
                WHERE capability_id = ?
                AND status != 'retired'
            """, (
                time.time(),
                capability_id,
            ))

            conn.execute("""
                UPDATE capability_assignments
                SET status = 'inactive'
                WHERE capability_id = ?
            """, (capability_id,))

        if cursor.rowcount:
            self._record_event(
                "capability.retired",
                {"capability_id": capability_id},
            )

        return cursor.rowcount > 0

    def list_capabilities(
        self,
        category=None,
        status=None,
        limit=100,
    ):
        limit = max(1, min(int(limit), 500))

        sql = "SELECT * FROM capabilities WHERE 1=1"
        params = []

        if category:
            sql += " AND category = ?"
            params.append(category)

        if status:
            sql += " AND status = ?"
            params.append(status)

        sql += " ORDER BY updated_at DESC LIMIT ?"
        params.append(limit)

        with self.store.transaction() as conn:
            rows = conn.execute(sql, params).fetchall()

        result = []

        for row in rows:
            item = dict(row)
            item["metadata"] = json.loads(
                item.get("metadata") or "{}"
            )
            result.append(item)

        return result

    def statistics(self):
        with self.store.transaction() as conn:
            capabilities = conn.execute("""
                SELECT status, COUNT(*) AS total
                FROM capabilities
                GROUP BY status
            """).fetchall()

            versions = conn.execute("""
                SELECT status, COUNT(*) AS total
                FROM capability_versions
                GROUP BY status
            """).fetchall()

            assignments = conn.execute("""
                SELECT COUNT(*) AS total
                FROM capability_assignments
                WHERE status = 'active'
            """).fetchone()

        return {
            "capabilities": [
                dict(row) for row in capabilities
            ],
            "versions": [
                dict(row) for row in versions
            ],
            "active_assignments": assignments["total"],
        }
