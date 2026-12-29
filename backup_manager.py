import hashlib
import json
import shutil
import sqlite3

from datetime import datetime
from pathlib import Path


BASE_DIR = Path(__file__).resolve().parent
BACKUP_DIR = BASE_DIR / "backups"
DB_FILE = BASE_DIR / "jarvis_memory.db"

SOURCE_FILES = [
    "main.py",
    "memory.py",
    "permissions.py",
    "error_handler.py",
    "backup_manager.py",
    ".gitignore",
    "jarvis_memory.json",
]


def calculate_hash(file_path):
    sha256 = hashlib.sha256()

    with open(file_path, "rb") as file:
        for chunk in iter(lambda: file.read(65536), b""):
            sha256.update(chunk)

    return sha256.hexdigest()


def create_backup():
    BACKUP_DIR.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = BACKUP_DIR / f"backup_{timestamp}"

    if target.exists():
        raise FileExistsError("Bu yedek klasoru zaten mevcut.")

    target.mkdir()

    copied_files = []

    for filename in SOURCE_FILES:
        source = BASE_DIR / filename

        if source.is_file():
            destination = target / filename
            shutil.copy2(source, destination)
            copied_files.append(filename)

    if not DB_FILE.is_file():
        raise FileNotFoundError("JARVIS veritabani bulunamadi.")

    backup_db = target / "jarvis_memory.db"

    with sqlite3.connect(DB_FILE) as source_db:
        with sqlite3.connect(backup_db) as target_db:
            source_db.backup(target_db)

    manifest = {
        "created_at": datetime.now().astimezone().isoformat(),
        "files": {}
    }

    for filename in copied_files:
        manifest["files"][filename] = calculate_hash(
            target / filename
        )

    manifest["files"]["jarvis_memory.db"] = calculate_hash(
        backup_db
    )

    with open(target / "manifest.json", "w", encoding="utf-8") as file:
        json.dump(manifest, file, indent=4, ensure_ascii=False)

    print("YEDEK OLUŞTURULDU:", target.name)
    print("Dosya sayisi:", len(manifest["files"]))

    return target


def list_backups():
    if not BACKUP_DIR.exists():
        print("Henuz yedek bulunmuyor.")
        return

    backups = sorted(
        BACKUP_DIR.glob("backup_*"),
        reverse=True
    )

    if not backups:
        print("Henuz otomatik yedek bulunmuyor.")
        return

    print("\n--- JARVIS YEDEKLERİ ---")

    for index, backup in enumerate(backups, 1):
        print(f"{index}. {backup.name}")


def verify_backup(backup_name):
    backup = BACKUP_DIR / backup_name

    if not backup.is_dir() or backup.parent != BACKUP_DIR:
        print("Gecersiz yedek klasoru.")
        return False

    manifest_file = backup / "manifest.json"

    if not manifest_file.is_file():
        print("Yedek manifest dosyasi bulunamadi.")
        return False

    try:
        with open(manifest_file, encoding="utf-8") as file:
            manifest = json.load(file)

        for filename, expected_hash in manifest["files"].items():
            file_path = backup / filename

            if not file_path.is_file():
                print("Eksik dosya:", filename)
                return False

            if calculate_hash(file_path) != expected_hash:
                print("Dosya dogrulamasi basarisiz:", filename)
                return False

        database = backup / "jarvis_memory.db"

        with sqlite3.connect(database) as db:
            result = db.execute("PRAGMA integrity_check").fetchone()[0]

        if result != "ok":
            print("Veritabani butunluk kontrolu basarisiz.")
            return False

        print("YEDEK DOGRULANDI:", backup_name)
        return True

    except Exception as error:
        print("Yedek kontrol hatasi:", type(error).__name__)
        return False
