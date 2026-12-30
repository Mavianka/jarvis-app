import json
import threading
import uuid
from datetime import datetime, timezone
from pathlib import Path


class EventBus:
    """JARVIS modulleri arasinda olay tabanli iletisim."""

    def __init__(self, log_file=None, data_store=None):
        self.log_file = Path(log_file) if log_file else None
        self.data_store = data_store
        self._subscribers = {}
        self._lock = threading.RLock()

    def subscribe(self, event_type, callback):
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("Gecerli olay turu gerekli.")
        if not callable(callback):
            raise TypeError("Callback fonksiyon olmalidir.")

        token = uuid.uuid4().hex
        with self._lock:
            self._subscribers.setdefault(event_type, {})[token] = callback
        return token

    def unsubscribe(self, event_type, token):
        with self._lock:
            subscribers = self._subscribers.get(event_type, {})
            if token not in subscribers:
                return False
            del subscribers[token]
            if not subscribers:
                self._subscribers.pop(event_type, None)
            return True

    def publish(self, event_type, source, payload=None,
                correlation_id=None, causation_id=None):
        if not isinstance(event_type, str) or not event_type.strip():
            raise ValueError("Gecerli olay turu gerekli.")
        if not isinstance(source, str) or not source.strip():
            raise ValueError("Gecerli olay kaynagi gerekli.")
        if payload is None:
            payload = {}
        if not isinstance(payload, dict):
            raise TypeError("Olay verisi sozluk olmalidir.")

        # JSON uyumlulugunu dogrula ve veriyi bagimsiz hale getir.
        safe_payload = json.loads(json.dumps(payload, ensure_ascii=False))

        event = {
            "event_id": "evt_" + uuid.uuid4().hex[:12],
            "event_type": event_type.strip(),
            "source": source.strip(),
            "payload": safe_payload,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "correlation_id": correlation_id,
            "causation_id": causation_id
        }

        warnings = []
        with self._lock:
            if self.data_store is not None:
                self.data_store.record_event(event)

            if self.log_file:
                try:
                    self.log_file.parent.mkdir(parents=True, exist_ok=True)
                    with self.log_file.open("a", encoding="utf-8") as file:
                        file.write(json.dumps(event, ensure_ascii=False) + "\n")
                except Exception as error:
                    warnings.append(type(error).__name__)

            callbacks = list(self._subscribers.get(event_type, {}).values())
            callbacks += list(self._subscribers.get("*", {}).values())

        errors = []
        for callback in callbacks:
            try:
                callback(dict(event))
            except Exception as error:
                errors.append(type(error).__name__)

        return {
            "success": True,
            "event": event,
            "delivered": len(callbacks) - len(errors),
            "errors": errors,
            "warnings": warnings
        }

    def read_events(self, event_type=None, limit=100):
        if isinstance(limit, bool) or not isinstance(limit, int) or limit < 1:
            raise ValueError("Limit pozitif bir tam sayi olmalidir.")
        if event_type is not None and (
            not isinstance(event_type, str) or not event_type.strip()
        ):
            raise ValueError("Gecersiz olay turu.")
        if self.data_store is not None:
            return self.data_store.read_events(
                event_type=event_type,
                limit=limit,
            )

        if not self.log_file or not self.log_file.exists():
            return []

        events = []
        with self._lock:
            with self.log_file.open("r", encoding="utf-8") as file:
                for line in file:
                    if not line.strip():
                        continue
                    event = json.loads(line)
                    if event_type is None or event.get("event_type") == event_type:
                        events.append(event)
                        if len(events) >= limit:
                            break
        return events
