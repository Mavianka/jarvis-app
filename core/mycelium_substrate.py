"""Kalici miselyum sinyal alani ve dagitik ajan koordinasyonu."""

import json
import math
import uuid
from datetime import datetime, timedelta, timezone


def _now():
    return datetime.now(timezone.utc)


def _iso(value):
    return value.isoformat()


def _id():
    return "signal_" + uuid.uuid4().hex


class MyceliumSubstrate:
    MAX_DEPTH = 12
    MAX_CHILDREN = 20
    MAX_ATTEMPTS = 8
    MAX_PAYLOAD = 65536

    def __init__(self, data_store, event_bus, network, lifecycle):
        self.store = data_store
        self.events = event_bus
        self.network = network
        self.lifecycle = lifecycle
        self._initialize()

    def _initialize(self):
        with self.store.transaction() as db:
            db.execute("""
                CREATE TABLE IF NOT EXISTS mycelium_signals (
                    signal_id TEXT PRIMARY KEY,
                    domain TEXT NOT NULL,
                    signal_type TEXT NOT NULL,
                    payload TEXT NOT NULL,
                    strength REAL NOT NULL,
                    priority REAL NOT NULL,
                    parent_id TEXT,
                    root_id TEXT NOT NULL,
                    depth INTEGER NOT NULL,
                    emitted_by TEXT NOT NULL,
                    claimed_by TEXT,
                    status TEXT NOT NULL,
                    attempts INTEGER NOT NULL,
                    max_attempts INTEGER NOT NULL,
                    available_at TEXT NOT NULL,
                    lease_until TEXT,
                    expires_at TEXT,
                    created_at TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    completed_at TEXT,
                    result TEXT,
                    last_error TEXT,
                    FOREIGN KEY(parent_id)
                        REFERENCES mycelium_signals(signal_id)
                )
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_mycelium_ready
                ON mycelium_signals(status, domain, available_at)
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_mycelium_parent
                ON mycelium_signals(parent_id)
            """)
            db.execute("""
                CREATE INDEX IF NOT EXISTS idx_mycelium_expiry
                ON mycelium_signals(expires_at, lease_until)
            """)

    @staticmethod
    def _text(value, field):
        if not isinstance(value, str) or not value.strip():
            raise ValueError(f"Gecersiz alan: {field}")
        value = value.strip()
        if len(value) > 200:
            raise ValueError(f"{field} cok uzun.")
        return value

    @staticmethod
    def _number(value, field, low, high):
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise ValueError(f"Gecersiz sayi: {field}")
        value = float(value)
        if not math.isfinite(value) or not low <= value <= high:
            raise ValueError(f"{field} sinir disinda.")
        return value

    def _agent(self, agent_id):
        agent_id = self._text(agent_id, "agent_id")
        agent = self.network.get_agent(agent_id)
        if agent is None:
            raise ValueError("Ajan kayitli degil.")
        state = self.lifecycle.get_state(agent_id)
        if not state or state["state"] != "active":
            raise PermissionError("Islem icin aktif ajan gerekli.")
        return agent

    @staticmethod
    def _decode(row):
        if row is None:
            return None
        item = dict(row)
        item["payload"] = json.loads(item["payload"])
        if item["result"] is not None:
            item["result"] = json.loads(item["result"])
        return item

    def emit(
        self, domain, signal_type, payload, emitted_by,
        strength=1.0, priority=1.0, parent_id=None,
        expires_in=None, max_attempts=5
    ):
        domain = self._text(domain, "domain")
        signal_type = self._text(signal_type, "signal_type")
        agent = self._agent(emitted_by)

        if not isinstance(payload, dict):
            raise TypeError("payload sozluk olmali.")
        encoded = json.dumps(
            payload, ensure_ascii=False, separators=(",", ":"),
            allow_nan=False
        )
        if len(encoded.encode("utf-8")) > self.MAX_PAYLOAD:
            raise ValueError("Sinyal verisi cok buyuk.")

        strength = self._number(strength, "strength", 0, 1)
        priority = self._number(priority, "priority", 0, 10)

        if isinstance(max_attempts, bool) or not isinstance(max_attempts, int):
            raise ValueError("max_attempts tam sayi olmali.")
        if not 1 <= max_attempts <= self.MAX_ATTEMPTS:
            raise ValueError("max_attempts sinir disinda.")

        if expires_in is not None:
            if isinstance(expires_in, bool) or not isinstance(expires_in, (int, float)):
                raise ValueError("expires_in sayisal olmali.")
            if not math.isfinite(expires_in) or not 1 <= expires_in <= 31536000:
                raise ValueError("Gecersiz expires_in.")

        now = _now()
        signal_id = _id()
        root_id = signal_id
        depth = 0

        with self.store.transaction() as db:
            if parent_id is not None:
                parent_id = self._text(parent_id, "parent_id")
                parent = db.execute(
                    "SELECT root_id, depth FROM mycelium_signals WHERE signal_id=?",
                    (parent_id,)
                ).fetchone()
                if parent is None:
                    raise ValueError("Ust sinyal bulunamadi.")
                root_id = parent["root_id"]
                depth = parent["depth"] + 1
                if depth > self.MAX_DEPTH:
                    raise ValueError("Maksimum dallanma derinligi asildi.")
                count = db.execute(
                    "SELECT COUNT(*) FROM mycelium_signals WHERE parent_id=?",
                    (parent_id,)
                ).fetchone()[0]
                if count >= self.MAX_CHILDREN:
                    raise ValueError("Alt sinyal siniri doldu.")

            expires = (
                _iso(now + timedelta(seconds=expires_in))
                if expires_in is not None else None
            )
            db.execute("""
                INSERT INTO mycelium_signals (
                    signal_id, domain, signal_type, payload,
                    strength, priority, parent_id, root_id, depth,
                    emitted_by, status, attempts, max_attempts,
                    available_at, expires_at, created_at, updated_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, 'open', 0, ?, ?, ?, ?, ?)
            """, (
                signal_id, domain, signal_type, encoded,
                strength, priority, parent_id, root_id, depth,
                agent["id"], max_attempts, _iso(now), expires,
                _iso(now), _iso(now)
            ))

        self.events.publish(
            "mycelium.signal_emitted", "mycelium_substrate",
            {"signal_id": signal_id, "domain": domain, "parent_id": parent_id}
        )
        return signal_id

    def discover(self, agent_id, limit=20, min_strength=0.01):
        agent = self._agent(agent_id)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 200:
            raise ValueError("limit 1-200 arasinda olmali.")
        minimum = self._number(min_strength, "min_strength", 0, 1)
        now = _iso(_now())

        with self.store.transaction() as db:
            rows = db.execute("""
                SELECT * FROM mycelium_signals
                WHERE domain=? AND status='open'
                  AND available_at<=? AND strength>=?
                  AND (expires_at IS NULL OR expires_at>?)
                ORDER BY strength*priority DESC, created_at ASC
                LIMIT ?
            """, (agent["specialty"], now, minimum, now, limit)).fetchall()
        return [self._decode(row) for row in rows]

    def claim_next(self, agent_id, domains=None, lease_seconds=300, min_strength=0.01):
        agent = self._agent(agent_id)
        if isinstance(lease_seconds, bool) or not isinstance(lease_seconds, int):
            raise ValueError("lease_seconds tam sayi olmali.")
        if not 1 <= lease_seconds <= 86400:
            raise ValueError("Gecersiz lease suresi.")

        minimum = self._number(min_strength, "min_strength", 0, 1)
        if domains is None:
            domains = [agent["specialty"]]
        if not isinstance(domains, list) or not domains or len(domains) > 30:
            raise ValueError("Gecersiz uzmanlik listesi.")
        domains = list(dict.fromkeys(self._text(x, "domain") for x in domains))
        marks = ",".join("?" for _ in domains)

        now = _now()
        stamp = _iso(now)
        lease = _iso(now + timedelta(seconds=lease_seconds))

        with self.store.transaction() as db:
            db.execute("""
                UPDATE mycelium_signals
                SET status=CASE WHEN attempts>=max_attempts
                                THEN 'failed' ELSE 'open' END,
                    claimed_by=NULL, lease_until=NULL, updated_at=?
                WHERE status='claimed' AND lease_until<=?
            """, (stamp, stamp))

            row = db.execute(f"""
                SELECT signal_id FROM mycelium_signals
                WHERE domain IN ({marks}) AND status='open'
                  AND available_at<=? AND strength>=?
                  AND attempts<max_attempts
                  AND (expires_at IS NULL OR expires_at>?)
                ORDER BY strength*priority DESC, created_at ASC
                LIMIT 1
            """, (*domains, stamp, minimum, stamp)).fetchone()

            if row is None:
                return None

            changed = db.execute("""
                UPDATE mycelium_signals
                SET status='claimed', claimed_by=?, lease_until=?,
                    attempts=attempts+1, updated_at=?
                WHERE signal_id=? AND status='open'
            """, (agent["id"], lease, stamp, row["signal_id"]))

            if changed.rowcount != 1:
                return None

            claimed = db.execute(
                "SELECT * FROM mycelium_signals WHERE signal_id=?",
                (row["signal_id"],)
            ).fetchone()

        self.events.publish(
            "mycelium.signal_claimed", "mycelium_substrate",
            {"signal_id": row["signal_id"], "agent_id": agent["id"]}
        )
        return self._decode(claimed)

    def complete(self, signal_id, agent_id, result=None):
        agent = self._agent(agent_id)
        signal_id = self._text(signal_id, "signal_id")
        if result is not None and not isinstance(result, dict):
            raise TypeError("result sozluk olmali.")
        encoded = json.dumps(result, ensure_ascii=False, allow_nan=False) if result is not None else None
        if encoded and len(encoded.encode("utf-8")) > self.MAX_PAYLOAD:
            raise ValueError("Sonuc verisi cok buyuk.")

        now = _iso(_now())
        with self.store.transaction() as db:
            changed = db.execute("""
                UPDATE mycelium_signals
                SET status='completed', result=?, completed_at=?,
                    updated_at=?, claimed_by=NULL, lease_until=NULL
                WHERE signal_id=? AND status='claimed' AND claimed_by=?
            """, (encoded, now, now, signal_id, agent["id"]))
            if changed.rowcount != 1:
                raise ValueError("Sinyal bu ajan tarafindan sahiplenilmemis.")

        self.events.publish(
            "mycelium.signal_completed", "mycelium_substrate",
            {"signal_id": signal_id, "agent_id": agent["id"]}
        )
        return True

    def fail(self, signal_id, agent_id, error, retry_delay=30):
        agent = self._agent(agent_id)
        signal_id = self._text(signal_id, "signal_id")
        error = self._text(error, "error")[:1000]
        if isinstance(retry_delay, bool) or not isinstance(retry_delay, int) or not 0 <= retry_delay <= 86400:
            raise ValueError("Gecersiz retry_delay.")

        now = _now()
        stamp = _iso(now)
        with self.store.transaction() as db:
            row = db.execute("""
                SELECT attempts, max_attempts FROM mycelium_signals
                WHERE signal_id=? AND status='claimed' AND claimed_by=?
            """, (signal_id, agent["id"])).fetchone()
            if row is None:
                raise ValueError("Sahiplenilmis sinyal bulunamadi.")

            retry = row["attempts"] < row["max_attempts"]
            db.execute("""
                UPDATE mycelium_signals
                SET status=?, last_error=?, available_at=?, updated_at=?,
                    claimed_by=NULL, lease_until=NULL
                WHERE signal_id=?
            """, (
                "open" if retry else "failed", error,
                _iso(now + timedelta(seconds=retry_delay)),
                stamp, signal_id
            ))

        self.events.publish(
            "mycelium.signal_failed", "mycelium_substrate",
            {"signal_id": signal_id, "agent_id": agent["id"], "retry": retry}
        )
        return {"success": True, "retry": retry}

    def branch(self, parent_id, agent_id, proposals):
        self._agent(agent_id)
        if not isinstance(proposals, list) or not proposals or len(proposals) > self.MAX_CHILDREN:
            raise ValueError("Gecersiz alt sinyal listesi.")

        parent = self.get_signal(parent_id)
        if parent is None:
            raise ValueError("Ust sinyal bulunamadi.")
        if parent["depth"] >= self.MAX_DEPTH:
            raise ValueError("Maksimum derinlik asildi.")

        with self.store.transaction() as db:
            count = db.execute(
                "SELECT COUNT(*) FROM mycelium_signals WHERE parent_id=?",
                (parent_id,)
            ).fetchone()[0]
        if count + len(proposals) > self.MAX_CHILDREN:
            raise ValueError("Alt sinyal siniri asildi.")

        created = []
        for item in proposals:
            if not isinstance(item, dict):
                raise TypeError("Alt sinyal onerisi sozluk olmali.")
            created.append(self.emit(
                item.get("domain", parent["domain"]),
                item.get("signal_type", "subtask"),
                item.get("payload", {}),
                agent_id,
                item.get("strength", 0.8),
                item.get("priority", 1.0),
                parent_id,
                item.get("expires_in"),
                item.get("max_attempts", 5)
            ))
        return created

    def decay(self, factor=0.95, limit=1000):
        factor = self._number(factor, "factor", 0.01, 1.0)
        if isinstance(limit, bool) or not isinstance(limit, int) or not 1 <= limit <= 10000:
            raise ValueError("limit 1-10000 arasinda olmali.")
        now = _iso(_now())

        with self.store.transaction() as db:
            rows = db.execute("""
                SELECT signal_id, strength FROM mycelium_signals
                WHERE status='open' ORDER BY updated_at ASC LIMIT ?
            """, (limit,)).fetchall()
            for row in rows:
                db.execute("""
                    UPDATE mycelium_signals SET strength=?, updated_at=?
                    WHERE signal_id=?
                """, (row["strength"] * factor, now, row["signal_id"]))

            expired = db.execute("""
                UPDATE mycelium_signals
                SET status='expired', claimed_by=NULL, lease_until=NULL,
                    updated_at=?
                WHERE status IN ('open','claimed')
                  AND expires_at IS NOT NULL AND expires_at<=?
            """, (now, now)).rowcount

        return {"decayed": len(rows), "expired": expired}

    def get_signal(self, signal_id):
        signal_id = self._text(signal_id, "signal_id")
        with self.store.transaction() as db:
            row = db.execute(
                "SELECT * FROM mycelium_signals WHERE signal_id=?",
                (signal_id,)
            ).fetchone()
        return self._decode(row)

    def stats(self):
        with self.store.transaction() as db:
            rows = db.execute("""
                SELECT status, COUNT(*) AS amount
                FROM mycelium_signals GROUP BY status
            """).fetchall()
        return {row["status"]: row["amount"] for row in rows}
