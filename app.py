"""JARVIS Android / Desktop Görsel Komuta Merkezi (Flet)."""

import json
import os
import pathlib
import shutil
import flet as ft

from core.system import JARVISCore


def _resolve_paths():
    base_src = pathlib.Path(__file__).resolve().parent
    storage = os.environ.get("FLET_APP_STORAGE_DATA")
    data_dir = pathlib.Path(storage) if storage else base_src
    data_dir.mkdir(parents=True, exist_ok=True)

    db_path = data_dir / "collaboration.db"
    registry_path = data_dir / "registry.json"
    bundled_registry = base_src / "agents" / "registry.json"

    if not registry_path.exists() and bundled_registry.exists():
        shutil.copy2(bundled_registry, registry_path)

    return str(db_path), (str(registry_path) if registry_path.exists() else None)


def _jfmt(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2, default=str)


def main(page: ft.Page):
    page.title = "JARVIS Komuta Merkezi"
    page.theme_mode = ft.ThemeMode.DARK
    page.padding = 12
    page.scroll = ft.ScrollMode.AUTO

    db_path, registry_path = _resolve_paths()
    jarvis = JARVISCore(db_path=db_path, registry_path=registry_path)

    status_box = ft.Text(selectable=True, size=12)
    domain_input = ft.TextField(label="Alan (domain)", value="research", expand=True)
    signal_input = ft.TextField(label="Görev / Sinyal açıklaması", multiline=True, min_lines=2)
    signal_msg = ft.Text(size=12, color=ft.Colors.GREEN_300)

    agents_col = ft.Column(spacing=8)

    mem_query = ft.TextField(label="Kolektif hafızada ara", expand=True)
    mem_results = ft.Text(selectable=True, size=12)
    mem_topic = ft.TextField(label="Yeni hafıza konusu")
    mem_content = ft.TextField(label="Yeni hafıza içeriği", multiline=True, min_lines=2)
    mem_msg = ft.Text(size=12, color=ft.Colors.GREEN_300)

    evo_col = ft.Column(spacing=8)
    evo_stats = ft.Text(selectable=True, size=12)

    def _first_agent_id():
        agents = jarvis.network.list_agents()
        if not agents:
            return "user"
        return agents[0].get("agent_id") or agents[0].get("id") or "user"

    def refresh_status(_=None):
        summary = {
            "sağlık": jarvis.store.health_check(),
            "ajan_sayısı": len(jarvis.network.list_agents()),
            "aktif_kümeler": len(jarvis.clusters.list_active()),
            "lab_projeleri": len(jarvis.agent_lab.list_projects()),
            "bekleyen_evrim_önerisi": len(jarvis.evolution.pending_proposals()),
            "miselyum": jarvis.mycelium.stats(),
            "kolektif_hafıza": jarvis.memory.statistics(),
            "modeller": jarvis.model_status(),
        }
        status_box.value = _jfmt(summary)
        page.update()

    def send_signal(_):
        dom = (domain_input.value or "").strip() or "general"
        txt = (signal_input.value or "").strip()
        if not txt:
            signal_msg.value = "Önce bir sinyal açıklaması yaz."
            signal_msg.color = ft.Colors.AMBER_300
            page.update()
            return
        try:
            sig = jarvis.mycelium.emit(
                domain=dom,
                signal_type="task",
                payload={"description": txt, "origin": "apk"},
                emitted_by=_first_agent_id(),
            )
            signal_input.value = ""
            signal_msg.value = f"Sinyal bırakıldı: {sig.get('signal_id', sig) if isinstance(sig, dict) else sig}"
            signal_msg.color = ft.Colors.GREEN_300
            refresh_status()
        except Exception as exc:
            signal_msg.value = f"Hata: {exc}"
            signal_msg.color = ft.Colors.RED_300
            page.update()

    def refresh_agents(_=None):
        agents_col.controls.clear()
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
            agents_col.controls.append(
                ft.Card(
                    content=ft.Container(
                        padding=10,
                        content=ft.Column(
                            spacing=2,
                            controls=[
                                ft.Text(f"{name} ({aid})", weight=ft.FontWeight.BOLD, size=14),
                                ft.Text(f"Uzmanlık: {spec} | Durum: {st}", size=12),
                            ],
                        ),
                    )
                )
            )
        if not agents:
            agents_col.controls.append(ft.Text("Kayıtlı ajan bulunamadı."))
        page.update()

    def search_memory(_=None):
        q = (mem_query.value or "").strip()
        if not q:
            mem_results.value = _jfmt(jarvis.memory.statistics())
        else:
            mem_results.value = _jfmt(jarvis.memory.retrieve(q))
        page.update()

    def add_memory(_):
        topic = (mem_topic.value or "").strip()
        content = (mem_content.value or "").strip()
        if not topic or not content:
            mem_msg.value = "Konu ve içerik gerekli."
            mem_msg.color = ft.Colors.AMBER_300
            page.update()
            return
        try:
            jarvis.memory.store_memory(
                topic=topic,
                content=content,
                source_agent=_first_agent_id(),
                domain=(domain_input.value or "general").strip() or "general",
                confidence=0.6,
            )
            mem_topic.value = ""
            mem_content.value = ""
            mem_msg.value = "Hafızaya kaydedildi."
            mem_msg.color = ft.Colors.GREEN_300
            search_memory()
        except Exception as exc:
            mem_msg.value = f"Hata: {exc}"
            mem_msg.color = ft.Colors.RED_300
            page.update()

    def review_proposal(proposal_id, decision):
        def _handler(_):
            jarvis.evolution.review(proposal_id, decision, reviewer="user", notes="APK onayı")
            refresh_evolution()
            refresh_status()
        return _handler

    def refresh_evolution(_=None):
        evo_col.controls.clear()
        evo_stats.value = _jfmt(jarvis.evolution.statistics())
        proposals = jarvis.evolution.pending_proposals()
        for p in proposals:
            pid = p.get("proposal_id") or p.get("id", "?")
            ptype = p.get("proposal_type", "-")
            target = p.get("target", "-")
            reason = p.get("reason", "-")
            evo_col.controls.append(
                ft.Card(
                    content=ft.Container(
                        padding=10,
                        content=ft.Column(
                            spacing=6,
                            controls=[
                                ft.Text(f"{ptype} → {target}", weight=ft.FontWeight.BOLD, size=13),
                                ft.Text(reason, size=12),
                                ft.Row(
                                    controls=[
                                        ft.ElevatedButton("Onayla", on_click=review_proposal(pid, "approved")),
                                        ft.OutlinedButton("Reddet", on_click=review_proposal(pid, "rejected")),
                                    ]
                                ),
                            ],
                        ),
                    )
                )
            )
        if not proposals:
            evo_col.controls.append(ft.Text("Bekleyen evrim önerisi yok."))
        page.update()

    tab_status = ft.Container(
        padding=10,
        content=ft.Column(
            spacing=10,
            controls=[
                ft.Row([domain_input, ft.ElevatedButton("Yenile", on_click=refresh_status)]),
                signal_input,
                ft.ElevatedButton("Substrata Sinyal Bırak", on_click=send_signal),
                signal_msg,
                ft.Text("Sistem Özeti", weight=ft.FontWeight.BOLD, size=15),
                status_box,
            ],
        ),
    )

    tab_agents = ft.Container(
        padding=10,
        content=ft.Column(
            spacing=10,
            controls=[
                ft.ElevatedButton("Ajanları Yenile", on_click=refresh_agents),
                agents_col,
            ],
        ),
    )

    tab_memory = ft.Container(
        padding=10,
        content=ft.Column(
            spacing=10,
            controls=[
                ft.Row([mem_query, ft.ElevatedButton("Ara", on_click=search_memory)]),
                mem_results,
                ft.Text("Yeni Hafıza Kaydı", weight=ft.FontWeight.BOLD, size=14),
                mem_topic,
                mem_content,
                ft.ElevatedButton("Kaydet", on_click=add_memory),
                mem_msg,
            ],
        ),
    )

    tab_evolution = ft.Container(
        padding=10,
        content=ft.Column(
            spacing=10,
            controls=[
                ft.ElevatedButton("Evrimi Yenile", on_click=refresh_evolution),
                evo_stats,
                evo_col,
            ],
        ),
    )

    page.add(
        ft.Text("JARVIS Organizması", size=20, weight=ft.FontWeight.BOLD),
        ft.Tabs(
            selected_index=0,
            animation_duration=150,
            tabs=[
                ft.Tab(text="Sinyal", content=tab_status),
                ft.Tab(text="Ajanlar", content=tab_agents),
                ft.Tab(text="Hafıza", content=tab_memory),
                ft.Tab(text="Evrim", content=tab_evolution),
            ],
        ),
    )

    refresh_status()
    refresh_agents()
    search_memory()
    refresh_evolution()


if __name__ == "__main__":
    ft.app(target=main) 
