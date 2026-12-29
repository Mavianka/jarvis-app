import sqlite3
from datetime import date, datetime

DB_FILE = "jarvis_memory.db"

VALID_PRIORITIES = ("dusuk", "normal", "yuksek", "kritik")


def connect():
    db = sqlite3.connect(DB_FILE)
    db.row_factory = sqlite3.Row
    return db


def load_memory():
    with connect() as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS notes (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                category TEXT NOT NULL DEFAULT 'genel'
            )
        """)

        db.execute("""
            CREATE TABLE IF NOT EXISTS tasks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                completed INTEGER NOT NULL DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                category TEXT NOT NULL DEFAULT 'genel',
                due_date TEXT,
                priority TEXT NOT NULL DEFAULT 'normal'
            )
        """)

        columns = [
            row["name"]
            for row in db.execute("PRAGMA table_info(tasks)")
        ]

        if "due_date" not in columns:
            db.execute("ALTER TABLE tasks ADD COLUMN due_date TEXT")

        if "priority" not in columns:
            db.execute(
                "ALTER TABLE tasks ADD COLUMN priority TEXT NOT NULL DEFAULT 'normal'"
            )

    return {"user_preferences": get_preferences()}


def get_preferences():
    with connect() as db:
        rows = db.execute("SELECT key, value FROM settings").fetchall()
        return {row["key"]: row["value"] for row in rows}


def add_note(memory, note, category="genel"):
    with connect() as db:
        db.execute(
            "INSERT INTO notes (content, category) VALUES (?, ?)",
            (note, category)
        )


def add_task(memory, task, category="genel",
             due_date=None, priority="normal"):

    priority = priority.lower()

    if priority not in VALID_PRIORITIES:
        print("Geçersiz öncelik.")
        return False

    if due_date:
        try:
            datetime.strptime(due_date, "%Y-%m-%d")
        except ValueError:
            print("Tarih YYYY-AA-GG biçiminde olmalı.")
            return False

    with connect() as db:
        db.execute("""
            INSERT INTO tasks (title, category, due_date, priority)
            VALUES (?, ?, ?, ?)
        """, (task, category, due_date, priority))

    return True


def show_tasks(memory, status="all"):
    query = """
        SELECT id, title, completed, category, due_date, priority
        FROM tasks
    """

    if status == "pending":
        query += " WHERE completed = 0"
    elif status == "completed":
        query += " WHERE completed = 1"

    query += """
        ORDER BY
        CASE priority
            WHEN 'kritik' THEN 1
            WHEN 'yuksek' THEN 2
            WHEN 'normal' THEN 3
            WHEN 'dusuk' THEN 4
        END,
        due_date IS NULL,
        due_date,
        id
    """

    with connect() as db:
        tasks = db.execute(query).fetchall()

    print("\n--- JARVIS GÖREVLERİ ---")

    if not tasks:
        print("Görev bulunamadı.")
        return

    for i, task in enumerate(tasks, 1):
        state = "Tamamlandı" if task["completed"] else "Bekliyor"
        due = task["due_date"] or "Tarih yok"

        print(
            f"{i}. {task['title']} - {state} "
            f"[{task['category']}] "
            f"[Öncelik: {task['priority']}] "
            f"[Son tarih: {due}]"
        )


def complete_task(memory, number):
    if number < 1:
        print("Geçersiz görev numarası.")
        return

    with connect() as db:
        task = db.execute(
            "SELECT id FROM tasks ORDER BY id LIMIT 1 OFFSET ?",
            (number - 1,)
        ).fetchone()

        if task is None:
            print("Geçersiz görev numarası.")
            return

        db.execute(
            "UPDATE tasks SET completed = 1 WHERE id = ?",
            (task["id"],)
        )

    print("Görev tamamlandı olarak işaretlendi.")


def search_notes(memory, keyword):
    with connect() as db:
        results = db.execute(
            "SELECT content, category FROM notes "
            "WHERE content LIKE ? ORDER BY id",
            ("%" + keyword + "%",)
        ).fetchall()

    print("\n--- NOT ARAMA SONUÇLARI ---")

    if not results:
        print("Eşleşen not bulunamadı.")
        return

    for item in results:
        print("- " + item["content"] + " [" + item["category"] + "]")


def search_tasks(memory, keyword):
    with connect() as db:
        results = db.execute("""
            SELECT title, completed, category, due_date, priority
            FROM tasks
            WHERE title LIKE ?
            ORDER BY id
        """, ("%" + keyword + "%",)).fetchall()

    print("\n--- GÖREV ARAMA SONUÇLARI ---")

    if not results:
        print("Eşleşen görev bulunamadı.")
        return

    for item in results:
        state = "Tamamlandı" if item["completed"] else "Bekliyor"
        print(
            f"- {item['title']} - {state} "
            f"[{item['category']}] "
            f"[{item['priority']}] "
            f"[{item['due_date'] or 'Tarih yok'}]"
        )


def show_categories(memory):
    with connect() as db:
        rows = db.execute("""
            SELECT category FROM notes
            UNION
            SELECT category FROM tasks
            ORDER BY category
        """).fetchall()

    print("\n--- JARVIS KATEGORİLERİ ---")

    if not rows:
        print("Henüz kategori bulunmuyor.")
        return

    for row in rows:
        print("- " + row["category"])


def show_upcoming_tasks(memory):
    today = date.today().isoformat()

    with connect() as db:
        tasks = db.execute("""
            SELECT title, due_date, priority, category
            FROM tasks
            WHERE completed = 0
              AND due_date IS NOT NULL
              AND due_date >= ?
            ORDER BY due_date
        """, (today,)).fetchall()

    print("\n--- YAKLAŞAN GÖREVLER ---")

    if not tasks:
        print("Yaklaşan tarihli görev bulunamadı.")
        return

    for task in tasks:
        print(
            f"- {task['title']} | {task['due_date']} "
            f"| {task['priority']} | {task['category']}"
        )


def show_memory(memory):
    preferences = get_preferences()

    with connect() as db:
        notes_count = db.execute(
            "SELECT COUNT(*) FROM notes"
        ).fetchone()[0]

        tasks_count = db.execute(
            "SELECT COUNT(*) FROM tasks"
        ).fetchone()[0]

    print("\n--- JARVIS HAFIZASI ---")
    print("Özerklik:", preferences.get("autonomy", "low"))
    print(
        "Onay politikası:",
        preferences.get("approval_policy", "important_and_risky_actions")
    )
    print("Kayıtlı not sayısı:", notes_count)
    print("Kayıtlı görev sayısı:", tasks_count)
