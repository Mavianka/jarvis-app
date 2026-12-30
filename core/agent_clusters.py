"""JARVIS - Dinamik Ajan Kümeleri ve Is Birligi."""

import json
import time
import uuid
import threading


class AgentClusters:
    def __init__(self, network, lifecycle, events, store):
        self.network = network
        self.lifecycle = lifecycle
        self.events = events
        self.store = store
        self._lock = threading.RLock()
        self._initialize()

    def _initialize(self):
        with self.store.transaction() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS agent_clusters (
                    cluster_id TEXT PRIMARY KEY,
                    name TEXT NOT NULL,
                    purpose TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    created_by TEXT,
                    created_at REAL NOT NULL,
                    expires_at REAL,
                    metadata TEXT NOT NULL DEFAULT '{}'
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS cluster_members (
                    cluster_id TEXT NOT NULL,
                    agent_id TEXT NOT NULL,
                    role TEXT NOT NULL DEFAULT 'member',
                    joined_at REAL NOT NULL,
                    status TEXT NOT NULL DEFAULT 'active',
                    PRIMARY KEY (cluster_id, agent_id),
                    FOREIGN KEY (cluster_id)
                        REFERENCES agent_clusters(cluster_id)
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_clusters_status
                ON agent_clusters(status, expires_at)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_cluster_members_agent
                ON cluster_members(agent_id, status)
            """)

    def _active_agent(self, agent_id):
        agent = self.network.get_agent(agent_id)
        state = self.lifecycle.get_state(agent_id)

        return bool(
            agent
            and state
            and state.get("state") == "active"
        )

    def create(
        self,
        name,
        purpose,
        domain="general",
        created_by=None,
        ttl=3600,
        metadata=None,
    ):
        if not isinstance(name, str) or not name.strip():
            raise ValueError("Kume adi bos olamaz.")

        if not isinstance(purpose, str) or not purpose.strip():
            raise ValueError("Kume amaci bos olamaz.")

        if not isinstance(domain, str) or not domain.strip():
            raise ValueError("Uzmanlik alani bos olamaz.")

        if created_by and not self._active_agent(created_by):
            raise ValueError("Olusturan ajan aktif degil.")

        ttl = max(60, min(int(ttl), 604800))

        if metadata is None:
            metadata = {}

        if not isinstance(metadata, dict):
            raise ValueError("Metadata sozluk olmali.")

        metadata_json = json.dumps(
            metadata, ensure_ascii=False
        )

        if len(metadata_json) > 16000:
            raise ValueError("Metadata cok buyuk.")

        cluster_id = uuid.uuid4().hex
        now = time.time()

        with self.store.transaction() as conn:
            conn.execute("""
                INSERT INTO agent_clusters (
                    cluster_id, name, purpose, domain,
                    status, created_by, created_at,
                    expires_at, metadata
                ) VALUES (?, ?, ?, ?, 'active', ?, ?, ?, ?)
            """, (
                cluster_id,
                name.strip(),
                purpose.strip(),
                domain.strip(),
                created_by,
                now,
                now + ttl,
                metadata_json,
            ))

        self.events.publish(
            "cluster.created",
            created_by or "jarvis",
            {
                "cluster_id": cluster_id,
                "name": name,
                "domain": domain,
            }
        )

        return cluster_id

    def add_member(
        self,
        cluster_id,
        agent_id,
        role="member",
    ):
        if not self._active_agent(agent_id):
            raise ValueError("Ajan aktif degil.")

        if role not in {"member", "specialist", "facilitator"}:
            raise ValueError("Gecersiz kume rolu.")

        now = time.time()

        with self.store.transaction() as conn:
            cluster = conn.execute("""
                SELECT status, expires_at
                FROM agent_clusters
                WHERE cluster_id = ?
            """, (cluster_id,)).fetchone()

            if not cluster or cluster["status"] != "active":
                raise ValueError("Aktif kume bulunamadi.")

            if cluster["expires_at"] and cluster["expires_at"] <= now:
                raise ValueError("Kumenin suresi dolmus.")

            conn.execute("""
                INSERT INTO cluster_members (
                    cluster_id, agent_id, role, joined_at, status
                ) VALUES (?, ?, ?, ?, 'active')
                ON CONFLICT(cluster_id, agent_id)
                DO UPDATE SET
                    role = excluded.role,
                    status = 'active',
                    joined_at = excluded.joined_at
            """, (cluster_id, agent_id, role, now))

        self.events.publish(
            "cluster.member_joined",
            agent_id,
            {
                "cluster_id": cluster_id,
                "role": role,
            }
        )

        return True

    def remove_member(self, cluster_id, agent_id):
        with self.store.transaction() as conn:
            cursor = conn.execute("""
                UPDATE cluster_members
                SET status = 'inactive'
                WHERE cluster_id = ?
                AND agent_id = ?
                AND status = 'active'
            """, (cluster_id, agent_id))

        if cursor.rowcount:
            self.events.publish(
                "cluster.member_left",
                agent_id,
                {"cluster_id": cluster_id}
            )

        return cursor.rowcount > 0

    def members(self, cluster_id):
        with self.store.transaction() as conn:
            rows = conn.execute("""
                SELECT cm.agent_id, cm.role, cm.joined_at,
                       a.name, a.specialty
                FROM cluster_members cm
                LEFT JOIN agents a ON a.id = cm.agent_id
                WHERE cm.cluster_id = ?
                AND cm.status = 'active'
            """, (cluster_id,)).fetchall()

        return [dict(row) for row in rows]

    def get(self, cluster_id):
        with self.store.transaction() as conn:
            row = conn.execute("""
                SELECT * FROM agent_clusters
                WHERE cluster_id = ?
            """, (cluster_id,)).fetchone()

        if not row:
            return None

        result = dict(row)
        result["metadata"] = json.loads(
            result.get("metadata") or "{}"
        )
        result["members"] = self.members(cluster_id)
        return result

    def list_active(self, domain=None):
        sql = """
            SELECT * FROM agent_clusters
            WHERE status = 'active'
            AND (expires_at IS NULL OR expires_at > ?)
        """
        params = [time.time()]

        if domain:
            sql += " AND domain = ?"
            params.append(domain)

        sql += " ORDER BY created_at DESC"

        with self.store.transaction() as conn:
            rows = conn.execute(sql, params).fetchall()

        return [dict(row) for row in rows]

    def find_suitable_agents(self, domain, limit=10):
        candidates = []

        for agent in self.network.list_agents():
            agent_id = agent.get("id")

            if not agent_id or not self._active_agent(agent_id):
                continue

            specialty = str(
                agent.get("specialty", "")
            ).lower()

            requested = domain.lower()

            score = 1.0 if requested == specialty else 0.0

            if requested in specialty or specialty in requested:
                score = max(score, 0.7)

            if score > 0:
                candidates.append({
                    "agent_id": agent_id,
                    "name": agent.get("name"),
                    "specialty": specialty,
                    "score": score,
                })

        candidates.sort(
            key=lambda item: item["score"],
            reverse=True
        )

        return candidates[:max(1, min(int(limit), 50))]

    def dissolve(self, cluster_id, reason="completed"):
        now = time.time()

        with self.store.transaction() as conn:
            cursor = conn.execute("""
                UPDATE agent_clusters
                SET status = 'dissolved',
                    metadata = json_set(
                        metadata, '$.dissolution_reason', ?
                    )
                WHERE cluster_id = ?
                AND status = 'active'
            """, (str(reason)[:500], cluster_id))

            conn.execute("""
                UPDATE cluster_members
                SET status = 'inactive'
                WHERE cluster_id = ?
            """, (cluster_id,))

        if cursor.rowcount:
            self.events.publish(
                "cluster.dissolved",
                "jarvis",
                {
                    "cluster_id": cluster_id,
                    "reason": reason,
                    "time": now,
                }
            )

        return cursor.rowcount > 0

    def expire_clusters(self):
        now = time.time()

        with self.store.transaction() as conn:
            rows = conn.execute("""
                SELECT cluster_id FROM agent_clusters
                WHERE status = 'active'
                AND expires_at IS NOT NULL
                AND expires_at <= ?
            """, (now,)).fetchall()

            ids = [row["cluster_id"] for row in rows]

            for cluster_id in ids:
                conn.execute("""
                    UPDATE agent_clusters
                    SET status = 'expired'
                    WHERE cluster_id = ?
                """, (cluster_id,))

                conn.execute("""
                    UPDATE cluster_members
                    SET status = 'inactive'
                    WHERE cluster_id = ?
                """, (cluster_id,))

        for cluster_id in ids:
            self.events.publish(
                "cluster.expired",
                "jarvis",
                {"cluster_id": cluster_id}
            )

        return len(ids)

    def statistics(self):
        with self.store.transaction() as conn:
            clusters = conn.execute("""
                SELECT status, COUNT(*) AS total
                FROM agent_clusters
                GROUP BY status
            """).fetchall()

            members = conn.execute("""
                SELECT COUNT(*) AS total
                FROM cluster_members
                WHERE status = 'active'
            """).fetchone()

        return {
            "clusters": [dict(row) for row in clusters],
            "active_memberships": members["total"],
        }
