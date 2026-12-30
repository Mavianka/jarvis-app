"""JARVIS - Kolektif Hafiza ve Bilgi Ekosistemi."""

import json
import time
import hashlib
import re


class CollectiveMemory:
    def __init__(self, data_store, event_bus, network):
        self.store = data_store
        self.events = event_bus
        self.network = network
        self._initialize()

    def _initialize(self):
        with self.store.transaction() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS collective_memories (
                    memory_id TEXT PRIMARY KEY,
                    topic TEXT NOT NULL,
                    content TEXT NOT NULL,
                    memory_type TEXT NOT NULL,
                    domain TEXT NOT NULL,
                    source_agent TEXT,
                    evidence TEXT,
                    confidence REAL NOT NULL DEFAULT 0.5,
                    relevance REAL NOT NULL DEFAULT 1.0,
                    access_count INTEGER NOT NULL DEFAULT 0,
                    created_at REAL NOT NULL,
                    updated_at REAL NOT NULL,
                    last_accessed REAL,
                    status TEXT NOT NULL DEFAULT 'active'
                )
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_memory_topic
                ON collective_memories(topic)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_memory_domain
                ON collective_memories(domain, status)
            """)
            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_memory_type
                ON collective_memories(memory_type, status)
            """)

    def _validate_text(self, value, field, maximum=20000):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(field + " bos olamaz.")
        value = value.strip()
        if len(value) > maximum:
            raise ValueError(field + " izin verilen uzunlugu asti.")
        return value

    def _make_id(self, topic, content, source):
        raw = (
            topic + "|" + content + "|" +
            str(source) + "|" + str(time.time_ns())
        )
        return hashlib.sha256(raw.encode()).hexdigest()[:32]

    def _tokens(self, value):
        return set(re.findall(r"\w+", value.lower()))

    def _similarity(self, first, second):
        a = self._tokens(first)
        b = self._tokens(second)
        if not a or not b:
            return 0.0
        return len(a & b) / len(a | b)

    def store_memory(
        self,
        topic,
        content,
        source_agent,
        domain="general",
        memory_type="semantic",
        evidence=None,
        confidence=0.5,
    ):
        topic = self._validate_text(topic, "Konu", 500)
        content = self._validate_text(content, "Icerik")
        domain = self._validate_text(domain, "Alan", 100)

        allowed_types = {
            "episodic", "semantic", "procedural", "collective"
        }
        if memory_type not in allowed_types:
            raise ValueError("Gecersiz hafiza turu.")

        if not self.network.agent_exists(source_agent):
            raise ValueError("Kaynak ajan bulunamadi.")

        confidence = float(confidence)
        if not 0.0 <= confidence <= 1.0:
            raise ValueError("Guven degeri 0 ile 1 arasinda olmali.")

        if evidence is None:
            evidence = []
        if not isinstance(evidence, list):
            raise ValueError("Kanıtlar liste biciminde olmali.")

        evidence_json = json.dumps(
            evidence, ensure_ascii=False
        )
        now = time.time()
        memory_id = self._make_id(topic, content, source_agent)

        with self.store.transaction() as conn:
            conn.execute("""
                INSERT INTO collective_memories (
                    memory_id, topic, content, memory_type,
                    domain, source_agent, evidence, confidence,
                    relevance, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, 1.0, ?, ?)
            """, (
                memory_id, topic, content, memory_type,
                domain, source_agent, evidence_json,
                confidence, now, now
            ))

        self.events.publish(
            "memory.created",
            source_agent,
            {
                "memory_id": memory_id,
                "topic": topic,
                "domain": domain,
            }
        )
        return memory_id

    def retrieve(
        self,
        query,
        domain=None,
        memory_type=None,
        limit=20,
        min_confidence=0.0,
    ):
        query = self._validate_text(query, "Arama", 1000)
        limit = max(1, min(int(limit), 100))
        min_confidence = max(
            0.0, min(float(min_confidence), 1.0)
        )

        sql = """
            SELECT * FROM collective_memories
            WHERE status = 'active'
            AND confidence >= ?
        """
        params = [min_confidence]

        if domain:
            sql += " AND domain = ?"
            params.append(domain)

        if memory_type:
            sql += " AND memory_type = ?"
            params.append(memory_type)

        sql += " ORDER BY updated_at DESC LIMIT 500"

        with self.store.transaction() as conn:
            rows = conn.execute(sql, params).fetchall()

        ranked = []
        for row in rows:
            item = dict(row)
            similarity = self._similarity(
                query, item["topic"] + " " + item["content"]
            )
            if similarity <= 0:
                continue

            age_days = max(
                0, (time.time() - item["updated_at"]) / 86400
            )
            freshness = 1.0 / (1.0 + age_days / 90)
            score = (
                similarity * 0.65
                + item["confidence"] * 0.20
                + freshness * 0.15
            ) * item["relevance"]

            item["score"] = round(score, 4)
            item["evidence"] = json.loads(
                item.get("evidence") or "[]"
            )
            ranked.append(item)

        ranked.sort(
            key=lambda item: item["score"], reverse=True
        )

        selected = ranked[:limit]
        now = time.time()

        if selected:
            with self.store.transaction() as conn:
                for item in selected:
                    conn.execute("""
                        UPDATE collective_memories
                        SET access_count = access_count + 1,
                            last_accessed = ?
                        WHERE memory_id = ?
                    """, (now, item["memory_id"]))

        return selected

    def reinforce(self, memory_id, amount=0.05):
        amount = max(0.0, min(float(amount), 0.25))

        with self.store.transaction() as conn:
            cursor = conn.execute("""
                UPDATE collective_memories
                SET confidence = MIN(1.0, confidence + ?),
                    relevance = MIN(2.0, relevance + ?),
                    updated_at = ?
                WHERE memory_id = ? AND status = 'active'
            """, (amount, amount, time.time(), memory_id))

        return cursor.rowcount > 0

    def archive(self, memory_id):
        with self.store.transaction() as conn:
            cursor = conn.execute("""
                UPDATE collective_memories
                SET status = 'archived', updated_at = ?
                WHERE memory_id = ? AND status = 'active'
            """, (time.time(), memory_id))

        return cursor.rowcount > 0

    def find_conflicts(self, topic, domain=None, threshold=0.25):
        topic = self._validate_text(topic, "Konu", 500)
        threshold = max(0.0, min(float(threshold), 1.0))

        sql = """
            SELECT * FROM collective_memories
            WHERE status = 'active'
        """
        params = []

        if domain:
            sql += " AND domain = ?"
            params.append(domain)

        sql += " ORDER BY updated_at DESC LIMIT 500"

        with self.store.transaction() as conn:
            rows = conn.execute(sql, params).fetchall()

        matches = []
        for row in rows:
            item = dict(row)
            similarity = self._similarity(
                topic, item["topic"]
            )
            if similarity >= threshold:
                item["evidence"] = json.loads(
                    item.get("evidence") or "[]"
                )
                matches.append(item)

        return matches

    def statistics(self):
        with self.store.transaction() as conn:
            rows = conn.execute("""
                SELECT memory_type, status, COUNT(*) AS total
                FROM collective_memories
                GROUP BY memory_type, status
            """).fetchall()

        return [dict(row) for row in rows]
