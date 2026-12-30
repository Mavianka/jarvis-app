"""main.py ile JARVISCore arasındaki hafif CLI köprüsü."""

import json
from core.system import JARVISCore

_CORE_INSTANCE = None


def get_core(db_path="collaboration.db", registry_path=None):
    global _CORE_INSTANCE
    if _CORE_INSTANCE is None:
        _CORE_INSTANCE = JARVISCore(
            db_path=db_path,
            registry_path=registry_path,
        )
    return _CORE_INSTANCE


def _fmt(data):
    if isinstance(data, (dict, list)):
        return json.dumps(data, ensure_ascii=False, indent=2, default=str)
    return str(data)


def help_text():
    return (
        "JARVIS Çekirdek Komutları:\n"
        "  jarvis durum                       -> Sistem, ajan, substrat ve model özeti\n"
        "  jarvis ajanlar                     -> Kayıtlı ajanları ve yaşam döngüsünü listeler\n"
        "  jarvis sinyaller                   -> Miselyum substrat istatistiklerini gösterir\n"
        "  jarvis sinyal: <alan> | <mesaj>    -> Substrata görev sinyali bırakır\n"
        "  jarvis hafiza: <sorgu>             -> Kolektif hafızada arama yapar\n"
        "  jarvis evrim                       -> Bekleyen evrim önerileri ve istatistikler\n"
        "  jarvis yardim                      -> Bu listeyi gösterir"
    )


def handle_core_command(command, core=None):
    """'jarvis ...' komutunu işler. İlgili değilse False, işlediyse True döner."""
    raw = (command or "").strip()
    lower = raw.lower()
    if not (lower == "jarvis" or lower.startswith("jarvis ") or lower.startswith("jarvis:")):
        return False

    if lower in ("jarvis", "jarvis yardim", "jarvis yardım"):
        print(help_text())
        return True

    jarvis = core if core is not None else get_core()

    if lower == "jarvis durum":
        summary = {
            "health": jarvis.store.health_check(),
            "agents": len(jarvis.network.list_agents()),
            "mycelium": jarvis.mycelium.stats(),
            "collective_memory": jarvis.memory.statistics(),
            "evolution": jarvis.evolution.statistics(),
            "pending_proposals": len(jarvis.evolution.pending_proposals()),
            "active_clusters": len(jarvis.clusters.list_active()),
            "lab_projects": len(jarvis.agent_lab.list_projects()),
            "ecosystem": jarvis.ecosystem_status(),
            "models": jarvis.model_status(),
        }
        print(_fmt(summary))
        return True

    if lower == "jarvis ajanlar":
        agents = jarvis.network.list_agents()
        states = jarvis.lifecycle.list_states()
        state_map = {}
        if isinstance(states, dict):
            state_map = states
        elif isinstance(states, list):
            for s in states:
                if isinstance(s, dict) and s.get("agent_id"):
                    state_map[s["agent_id"]] = s.get("state", "?")
        for a in agents:
            aid = a.get("agent_id") or a.get("id", "?")
            name = a.get("name", aid)
            spec = a.get("specialty", "-")
            st = state_map.get(aid, a.get("status", "?"))
            print(f"- {aid} | {name} | uzmanlık: {spec} | durum: {st}")
        if not agents:
            print("Kayıtlı ajan bulunamadı.")
        return True

    if lower == "jarvis sinyaller":
        print(_fmt(jarvis.mycelium.stats()))
        return True

    if lower.startswith("jarvis sinyal:"):
        body = raw.split(":", 1)[1].strip()
        parts = [p.strip() for p in body.split("|")]
        if len(parts) < 2 or not parts[0] or not parts[-1]:
            print("Kullanım: jarvis sinyal: <alan> | <mesaj>  (veya <alan> | <agent_id> | <mesaj>)")
            return True
        domain = parts[0]
        if len(parts) >= 3:
            emitted_by, text = parts[1], " | ".join(parts[2:])
        else:
            agents = jarvis.network.list_agents()
            emitted_by = (agents[0].get("agent_id") or agents[0].get("id")) if agents else "user"
            text = parts[1]
        try:
            sig = jarvis.mycelium.emit(
                domain=domain,
                signal_type="task",
                payload={"description": text, "origin": "cli"},
                emitted_by=emitted_by,
            )
            print("Sinyal bırakıldı:")
            print(_fmt(sig))
        except Exception as exc:
            print(f"Sinyal bırakılamadı: {exc}")
        return True

    if lower.startswith("jarvis hafiza:") or lower.startswith("jarvis hafıza:"):
        query = raw.split(":", 1)[1].strip()
        if not query:
            print("Kullanım: jarvis hafiza: <sorgu>")
            return True
        print(_fmt(jarvis.memory.retrieve(query)))
        return True

    if lower == "jarvis evrim":
        print(_fmt({
            "statistics": jarvis.evolution.statistics(),
            "pending_proposals": jarvis.evolution.pending_proposals(),
        }))
        return True

    print("Bilinmeyen çekirdek komutu.\n" + help_text())
    return True
