"""JARVIS merkezi ajan yaşam döngüsü yönetimi."""

from datetime import datetime, timezone

from permissions import check_permission


def _now():
    return datetime.now(timezone.utc).isoformat()


class AgentLifecycle:
    STATES = ("active", "paused", "retired")

    def __init__(self, network, data_store, event_bus):
        self.network = network
        self.store = data_store
        self.events = event_bus
        self._initialize()
        self._authority = self.network.attach_lifecycle(self)

        for agent in self.network.list_agents():
            self.register_agent(agent)

    def _initialize(self):
        with self.store.transaction() as connection:
            connection.execute("""
                CREATE TABLE IF NOT EXISTS agent_lifecycle (
                    agent_id TEXT PRIMARY KEY,
                    state TEXT NOT NULL,
                    updated_at TEXT NOT NULL,
                    reason TEXT
                )
            """)

    def register_agent(self, agent):
        """Yeni ajanı yaşam döngüsü tablosuna idempotent biçimde ekler."""
        if not isinstance(agent, dict) or not agent.get("id"):
            raise ValueError("Geçerli ajan kaydı gerekli.")

        state = "active" if agent.get("status") == "active" else "paused"

        with self.store.transaction() as connection:
            connection.execute(
                """
                INSERT OR IGNORE INTO agent_lifecycle
                    (agent_id, state, updated_at, reason)
                VALUES (?, ?, ?, ?)
                """,
                (agent["id"], state, _now(), "registration_sync"),
            )

        return self.get_state(agent["id"])

    def get_state(self, agent_id):
        if not self.network.agent_exists(agent_id):
            return None

        with self.store.transaction() as connection:
            row = connection.execute(
                "SELECT * FROM agent_lifecycle WHERE agent_id = ?",
                (agent_id,),
            ).fetchone()

        return dict(row) if row else None

    def list_states(self):
        with self.store.transaction() as connection:
            rows = connection.execute(
                "SELECT * FROM agent_lifecycle ORDER BY updated_at"
            ).fetchall()
        return [dict(row) for row in rows]

    def transition(self, agent_id, target, reason, approved=False):
        if target not in self.STATES:
            raise ValueError("Geçersiz yaşam döngüsü durumu.")

        if not isinstance(reason, str) or not reason.strip():
            raise ValueError("Geçiş gerekçesi zorunludur.")

        if not self.network.agent_exists(agent_id):
            raise ValueError("Ajan kayıtlı değil.")

        permission = check_permission(
            "manage_agent_lifecycle",
            approved=approved,
        )
        if not permission["allowed"]:
            raise PermissionError(permission["message"])

        current = self.get_state(agent_id)
        if current is None:
            self.register_agent(self.network.get_agent(agent_id))
            current = self.get_state(agent_id)

        old_state = current["state"]

        if old_state == "retired":
            raise ValueError(
                "Emekliye ayrılan ajan yeniden etkinleştirilemez."
            )

        if old_state == target:
            return False

        allowed = {
            "active": {"paused", "retired"},
            "paused": {"active", "retired"},
        }
        if target not in allowed.get(old_state, set()):
            raise ValueError("Geçersiz yaşam döngüsü geçişi.")

        now = _now()
        reason = reason.strip()

        # Önce merkezi kayıt güncellenir.
        with self.store.transaction() as connection:
            connection.execute(
                """
                UPDATE agent_lifecycle
                SET state = ?, updated_at = ?, reason = ?
                WHERE agent_id = ?
                """,
                (target, now, reason, agent_id),
            )

        network_status = "active" if target == "active" else "inactive"

        try:
            if not self.network._set_agent_status_from_lifecycle(
                agent_id,
                network_status,
                authority=self._authority,
            ):
                raise RuntimeError("Ajan kayıt durumu güncellenemedi.")
        except Exception:
            # Ağ güncellemesi başarısızsa merkezi kayıt eski haline döner.
            with self.store.transaction() as connection:
                connection.execute(
                    """
                    UPDATE agent_lifecycle
                    SET state = ?, updated_at = ?, reason = ?
                    WHERE agent_id = ?
                    """,
                    (old_state, _now(), "transition_rollback", agent_id),
                )
            raise

        self.events.publish(
            event_type="agent.lifecycle_changed",
            source="agent_lifecycle",
            payload={
                "agent_id": agent_id,
                "old_state": old_state,
                "new_state": target,
                "reason": reason,
            },
        )
        return True

    def pause(self, agent_id, reason, approved=False):
        return self.transition(
            agent_id, "paused", reason, approved
        )

    def resume(self, agent_id, reason, approved=False):
        return self.transition(
            agent_id, "active", reason, approved
        )

    def retire(self, agent_id, reason, approved=False):
        return self.transition(
            agent_id, "retired", reason, approved
        )
