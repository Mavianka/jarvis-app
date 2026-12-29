import json
import os

MEMORY_FILE = "jarvis_memory.json"

def load_memory():
    if os.path.exists(MEMORY_FILE):
        with open(MEMORY_FILE, "r", encoding="utf-8") as file:
            memory = json.load(file)
            memory.setdefault("tasks", [])
            memory.setdefault("notes", [])
            return memory

    memory = {
        "user_preferences": {
            "autonomy": "low",
            "approval_policy": "important_and_risky_actions"
        },
        "notes": [],
        "tasks": []
    }

    save_memory(memory)
    return memory

def save_memory(memory):
    with open(MEMORY_FILE, "w", encoding="utf-8") as file:
        json.dump(memory, file, ensure_ascii=False, indent=4)

def add_note(memory, note):
    memory["notes"].append(note)
    save_memory(memory)

def add_task(memory, task):
    memory["tasks"].append({
        "title": task,
        "completed": False
    })
    save_memory(memory)

def show_tasks(memory):
    print("\n--- JARVIS GÖREVLERİ ---")
    if not memory["tasks"]:
        print("Henüz görev yok.")
        return

    for i, task in enumerate(memory["tasks"], 1):
        status = "Tamamlandı" if task["completed"] else "Bekliyor"
        print(str(i) + ". " + task["title"] + " - " + status)

def complete_task(memory, number):
    if 1 <= number <= len(memory["tasks"]):
        memory["tasks"][number - 1]["completed"] = True
        save_memory(memory)
        print("Görev tamamlandı olarak işaretlendi.")
    else:
        print("Geçersiz görev numarası.")

def show_memory(memory):
    print("\n--- JARVIS HAFIZASI ---")
    print("Özerklik:", memory["user_preferences"]["autonomy"])
    print("Onay politikası:", memory["user_preferences"]["approval_policy"])
    print("Kayıtlı not sayısı:", len(memory["notes"]))
    print("Kayıtlı görev sayısı:", len(memory["tasks"]))
