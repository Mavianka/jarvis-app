"""JARVIS - Ekolojik Evrim ve Oz-Orgutlenme Motoru."""

import json
import time
import uuid
import threading


class EcologicalEvolution:
    def __init__(
        self,
        store,
        events,
        network,
        lifecycle,
        substrate,
        clusters,
        agent_lab,
    ):
        self.store = store
        self.events = events
        self.network = network
        self.lifecycle = lifecycle
        self.substrate = substrate
        self.clusters = clusters
        self.agent_lab = agent_lab
        self._lock = threading.RLock()
        self._initialize()

    def _initialize(self):
        with self.store.transaction() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS evolution_observations (
                    observation_id TEXT PRIMARY KEY,
                    agent_id TEXT,
                    domain TEXT NOT NULL,
                    observation_type TEXT NOT NULL,
                    score REAL NOT NULL,
                    details TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS evolution_proposals (
                    proposal_id TEXT PRIMARY KEY,
                    proposal_type TEXT NOT NULL,
                    target TEXT,
                    reason TEXT NOT NULL,
                    evidence TEXT NOT NULL,
                    risk TEXT NOT NULL,
                    status TEXT NOT NULL DEFAULT 'pending',
                    created_at REAL NOT NULL,
                    reviewed_at REAL,
                    reviewed_by TEXT
                )
            """)

            conn.execute("""
                CREATE TABLE IF NOT EXISTS evolution_metrics (
                    metric_id TEXT PRIMARY KEY,
                    metric_name TEXT NOT NULL,
                    metric_value REAL NOT NULL,
                    details TEXT NOT NULL,
                    created_at REAL NOT NULL
                )
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_evolution_proposals
                ON evolution_proposals(status, created_at)
            """)

            conn.execute("""
                CREATE INDEX IF NOT EXISTS idx_evolution_observations
                ON evolution_observations(domain, created_at)
            """)

    def observe(
        self,
        domain,
        observation_type,
        score,
        details=None,
        agent_id=None,
    ):
        if not isinstance(domain, str) or not domain.strip():
            raise ValueError("Uzmanlik alani bos olamaz.")

        if not isinstance(observation_type, str) or not observation_type.strip():
            raise ValueError("Gozlem turu bos olamaz.")

        score = float(score)

        if not 0 <= score <= 100:
            raise ValueError("Performans puani 0-100 arasinda olmali.")

        if details is None:
            details = {}

        if not isinstance(details, dict):
            raise ValueError("Detaylar sozluk olmali.")

        if agent_id and not self.network.agent_exists(agent_id):
            raise ValueError("Ajan bulunamadi.")

        observation_id = uuid.uuid4().hex
        now = time.time()

        with self.store.transaction() as conn:
            conn.execute("""
                INSERT INTO evolution_observations (
                    observation_id, agent_id, domain,
                    observation_type, score, details,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, ?)
            """, (
                observation_id,
                agent_id,
                domain.strip(),
                observation_type.strip(),
                score,
                json.dumps(details, ensure_ascii=False),
                now,
            ))

        self.events.publish(
            "evolution.observation",
            agent_id or "jarvis",
            {
                "observation_id": observation_id,
                "domain": domain,
                "score": score,
            }
        )

        return observation_id

    def propose(
        self,
        proposal_type,
        target,
        reason,
        evidence=None,
        risk="medium",
    ):
        allowed = {
            "create_agent",
            "merge_agents",
            "split_agent",
            "retire_agent",
            "change_specialty",
            "create_cluster",
            "dissolve_cluster",
            "strengthen_path",
            "prune_path",
            "resource_adjustment",
        }

        if proposal_type not in allowed:
            raise ValueError("Gecersiz evrim onerisi.")

        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("Oneri gerekcesi gerekli.")

        if risk not in {"low", "medium", "high", "critical"}:
            raise ValueError("Gecersiz risk seviyesi.")

        if evidence is None:
            evidence = []

        if not isinstance(evidence, list):
            raise ValueError("Kanıtlar liste olmali.")

        proposal_id = uuid.uuid4().hex
        now = time.time()

        with self.store.transaction() as conn:
            conn.execute("""
                INSERT INTO evolution_proposals (
                    proposal_id, proposal_type, target,
                    reason, evidence, risk, status,
                    created_at
                ) VALUES (?, ?, ?, ?, ?, ?, 'pending', ?)
            """, (
                proposal_id,
                proposal_type,
                target,
                reason.strip(),
                json.dumps(evidence, ensure_ascii=False),
                risk,
                now,
            ))

        self.events.publish(
            "evolution.proposal_created",
            "jarvis",
            {
                "proposal_id": proposal_id,
                "proposal_type": proposal_type,
                "risk": risk,
            }
        )

        return proposal_id

    def review(self, proposal_id, decision, reviewer="user", notes=""):
        if decision not in {"approved", "rejected"}:
            raise ValueError("Karar approved veya rejected olmali.")

        with self.store.transaction() as conn:
            row = conn.execute("""
                SELECT status, proposal_type
                FROM evolution_proposals
                WHERE proposal_id = ?
            """, (proposal_id,)).fetchone()

            if not row:
                raise ValueError("Evrim onerisi bulunamadi.")

            if row["status"] != "pending":
                raise ValueError("Oneri daha once degerlendirilmis.")

            conn.execute("""
                UPDATE evolution_proposals
                SET status = ?,
                    reviewed_at = ?,
                    reviewed_by = ?
                WHERE proposal_id = ?
            """, (
                decision,
                time.time(),
                str(reviewer)[:150],
                proposal_id,
            ))

        self.events.publish(
            "evolution.proposal_reviewed",
            str(reviewer),
            {
                "proposal_id": proposal_id,
                "decision": decision,
                "notes": str(notes)[:2000],
            }
        )

        return True

    def domain_metrics(self, domain, days=30):
        days = max(1, min(int(days), 365))
        cutoff = time.time() - days * 86400

        with self.store.transaction() as conn:
            rows = conn.execute("""
                SELECT score, observation_type, COUNT(*) AS total
                FROM evolution_observations
                WHERE domain = ? AND created_at >= ?
                GROUP BY observation_type
            """, (domain, cutoff)).fetchall()

            total = conn.execute("""
                SELECT COUNT(*) AS amount,
                       AVG(score) AS average,
                       MIN(score) AS minimum,
                       MAX(score) AS maximum
                FROM evolution_observations
                WHERE domain = ? AND created_at >= ?
            """, (domain, cutoff)).fetchone()

        return {
            "domain": domain,
            "period_days": days,
            "observations": total["amount"],
            "average_score": (
                round(total["average"], 2)
                if total["average"] is not None else None
            ),
            "minimum_score": total["minimum"],
            "maximum_score": total["maximum"],
            "by_type": [dict(row) for row in rows],
        }

    def agent_metrics(self, agent_id, days=30):
        days = max(1, min(int(days), 365))
        cutoff = time.time() - days * 86400

        with self.store.transaction() as conn:
            row = conn.execute("""
                SELECT COUNT(*) AS observations,
                       AVG(score) AS average,
                       MIN(score) AS minimum,
                       MAX(score) AS maximum
                FROM evolution_observations
                WHERE agent_id = ? AND created_at >= ?
            """, (agent_id, cutoff)).fetchone()

        return {
            "agent_id": agent_id,
            "observations": row["observations"],
            "average_score": (
                round(row["average"], 2)
                if row["average"] is not None else None
            ),
            "minimum_score": row["minimum"],
            "maximum_score": row["maximum"],
        }

    def analyze(self, days=30):
        days = max(1, min(int(days), 365))
        agents = self.network.list_agents()
        domains = {}

        for agent in agents:
            specialty = agent.get("specialty", "general")

            if specialty not in domains:
                domains[specialty] = self.domain_metrics(
                    specialty, days
                )

        proposals = []

        for domain, metrics in domains.items():
            if metrics["observations"] < 3:
                continue

            average = metrics["average_score"]

            if average is None:
                continue

            if average < 40:
                proposals.append(self.propose(
                    "create_agent",
                    domain,
                    "Uzmanlik alaninda dusuk performans gozlemlendi.",
                    evidence=[metrics],
                    risk="medium",
                ))

            elif average >= 85:
                proposals.append(self.propose(
                    "strengthen_path",
                    domain,
                    "Uzmanlik alaninda yuksek performans gozlemlendi.",
                    evidence=[metrics],
                    risk="low",
                ))

        substrate_stats = self.substrate.stats()

        report = {
            "created_at": time.time(),
            "domains": domains,
            "substrate": substrate_stats,
            "proposals_created": proposals,
            "agent_count": len(agents),
            "cluster_count": len(
                self.clusters.list_active()
            ),
        }

        self.events.publish(
            "evolution.analysis_completed",
            "jarvis",
            {
                "agent_count": report["agent_count"],
                "proposals_created": len(proposals),
            }
        )

        return report

    def pending_proposals(self, limit=100):
        limit = max(1, min(int(limit), 500))

        with self.store.transaction() as conn:
            rows = conn.execute("""
                SELECT * FROM evolution_proposals
                WHERE status = 'pending'
                ORDER BY created_at DESC
                LIMIT ?
            """, (limit,)).fetchall()

        result = []

        for row in rows:
            item = dict(row)
            item["evidence"] = json.loads(item["evidence"])
            result.append(item)

        return result

    def statistics(self):
        with self.store.transaction() as conn:
            proposals = conn.execute("""
                SELECT status, COUNT(*) AS total
                FROM evolution_proposals
                GROUP BY status
            """).fetchall()

            observations = conn.execute("""
                SELECT COUNT(*) AS total
                FROM evolution_observations
            """).fetchone()

        return {
            "proposals": [dict(row) for row in proposals],
            "observations": observations["total"],
        }
