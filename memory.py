import sqlite3

DB_FILE = "jarvis_memory.db"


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
                category TEXT NOT NULL DEFAULT 'genel'
            )
        """)
        db.execute("""
            CREATE TABLE IF NOT EXISTS settings (
                key TEXT PRIMARY KEY,
                value TEXT NOT NULL
            )
        """)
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


def add_task(memory, task, category="genel"):
    with connect() as db:
        db.execute(
            "INSERT INTO tasks (title, category) VALUES (?, ?)",
            (task, category)
        )


def show_tasks(memory):
    with connect() as db:
        tasks = db.execute(
            "SELECT id, title, completed, category FROM tasks ORDER BY id"
        ).fetchall()

    print("\n--- JARVIS GÖREVLERİ ---")
    if not tasks:
        print("Henüz görev yok.")
        return

    for i, task in enumerate(tasks, 1):
        status = "Tamamlandı" if task["completed"] else "Bekliyor"
        print(
            str(i) + ". " + task["title"]
            + " - " + status
            + " [" + task["category"] + "]"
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
        results = db.execute(
            "SELECT title, completed, category FROM tasks "
            "WHERE title LIKE ? ORDER BY id",
            ("%" + keyword + "%",)
        ).fetchall()

    print("\n--- GÖREV ARAMA SONUÇLARI ---")
    if not results:
        print("Eşleşen görev bulunamadı.")
        return

    for item in results:
        status = "Tamamlandı" if item["completed"] else "Bekliyor"
        print(
            "- " + item["title"] + " - " + status
            + " [" + item["category"] + "]"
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
