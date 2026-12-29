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

    for task in tasks:
        state = "Tamamlandı" if task["completed"] else "Bekliyor"
        due = task["due_date"] or "Tarih yok"
        print(
            f"ID: {task['id']} | {task['title']} - {state} "
            f"[{task['category']}] "
            f"[Öncelik: {task['priority']}] "
            f"[Son tarih: {due}]"
        )


def complete_task(memory, task_id):
    if task_id < 1:
        print("Geçersiz görev ID.")
        return

    with connect() as db:
        task = db.execute(
            "SELECT id FROM tasks WHERE id = ?",
            (task_id,)
        ).fetchone()

        if task is None:
            print("Bu ID ile görev bulunamadı.")
            return

        db.execute(
            "UPDATE tasks SET completed = 1 WHERE id = ?",
            (task_id,)
        )

    print("Görev tamamlandı olarak işaretlendi.")


def edit_task(memory, task_id, title=None,
              category=None, due_date="-", priority=None):

    if title is not None and not title.strip():
        print("Görev başlığı boş olamaz.")
        return False

    if due_date == "yok":
        due_date = None
    elif due_date != "-" and due_date:
        try:
            datetime.strptime(due_date, "%Y-%m-%d")
        except ValueError:
            print("Tarih YYYY-AA-GG biçiminde olmalı.")
            return False

    if priority is not None:
        priority = priority.lower()
        if priority not in VALID_PRIORITIES:
            print("Geçersiz öncelik.")
            return False

    with connect() as db:
        task = db.execute(
            "SELECT id FROM tasks WHERE id = ?",
            (task_id,)
        ).fetchone()

        if task is None:
            print("Bu ID ile görev bulunamadı.")
            return False

        if title is not None:
            db.execute(
                "UPDATE tasks SET title = ? WHERE id = ?",
                (title.strip(), task_id)
            )

        if category is not None:
            db.execute(
                "UPDATE tasks SET category = ? WHERE id = ?",
                (category.strip() or "genel", task_id)
            )

        if due_date != "-":
            db.execute(
                "UPDATE tasks SET due_date = ? WHERE id = ?",
                (due_date or None, task_id)
            )

        if priority is not None:
            db.execute(
                "UPDATE tasks SET priority = ? WHERE id = ?",
                (priority, task_id)
            )

    print("Görev güncellendi.")
    return True


def delete_task(memory, task_id):
    with connect() as db:
        task = db.execute(
            "SELECT title FROM tasks WHERE id = ?",
            (task_id,)
        ).fetchone()

        if task is None:
            print("Bu ID ile görev bulunamadı.")
            return False

        db.execute(
            "DELETE FROM tasks WHERE id = ?",
            (task_id,)
        )

    print("Görev silindi:", task["title"])
    return True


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


def show_overdue_tasks(memory):
    today = date.today().isoformat()

    with connect() as db:
        tasks = db.execute("""
            SELECT title, due_date, priority, category
            FROM tasks
            WHERE completed = 0
              AND due_date IS NOT NULL
              AND due_date < ?
            ORDER BY due_date ASC
        """, (today,)).fetchall()

    print("\n--- GECİKEN GÖREVLER ---")

    if not tasks:
        print("Geciken görev bulunmuyor.")
        return

    for task in tasks:
        print(
            f"- {task['title']} | Son tarih: {task['due_date']} "
            f"| Öncelik: {task['priority']} "
            f"| Kategori: {task['category']}"
        )


def show_daily_summary(memory):
    today = date.today().isoformat()

    with connect() as db:
        overdue = db.execute("""
            SELECT title, due_date, priority
            FROM tasks
            WHERE completed = 0
              AND due_date < ?
            ORDER BY due_date
        """, (today,)).fetchall()

        due_today = db.execute("""
            SELECT title, priority
            FROM tasks
            WHERE completed = 0
              AND due_date = ?
            ORDER BY priority
        """, (today,)).fetchall()

        upcoming = db.execute("""
            SELECT title, due_date, priority
            FROM tasks
            WHERE completed = 0
              AND due_date > ?
            ORDER BY due_date
            LIMIT 5
        """, (today,)).fetchall()

        important = db.execute("""
            SELECT title, priority, due_date
            FROM tasks
            WHERE completed = 0
              AND priority IN ('yuksek', 'kritik')
            ORDER BY
                CASE priority
                    WHEN 'kritik' THEN 1
                    WHEN 'yuksek' THEN 2
                END,
                due_date
        """).fetchall()

    print("\n========== JARVIS GÜNLÜK ÖZET ==========")
    print("Tarih:", today)

    print("\nGECİKEN GÖREVLER:", len(overdue))
    for task in overdue:
        print("-", task["title"], "|", task["due_date"],
              "|", task["priority"])

    print("\nBUGÜNÜN GÖREVLERİ:", len(due_today))
    for task in due_today:
        print("-", task["title"], "|", task["priority"])

    print("\nYAKLAŞAN GÖREVLER:", len(upcoming))
    for task in upcoming:
        print("-", task["title"], "|", task["due_date"],
              "|", task["priority"])

    print("\nYÜKSEK VE KRİTİK ÖNCELİKLİ GÖREVLER:", len(important))
    for task in important:
        print("-", task["title"], "|", task["priority"],
              "|", task["due_date"] or "Tarih yok")

    print("\n========================================")
