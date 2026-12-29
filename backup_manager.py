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

    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
    target = BACKUP_DIR / f"backup_{timestamp}"
    staging = BACKUP_DIR / f".staging_{timestamp}"

    staging.mkdir()

    try:
        copied_files = []

        for filename in SOURCE_FILES:
            source = BASE_DIR / filename

            if source.is_file():
                destination = staging / filename
                shutil.copy2(source, destination)
                copied_files.append(filename)

        if not DB_FILE.is_file():
            raise FileNotFoundError("JARVIS veritabani bulunamadi.")

        backup_db = staging / "jarvis_memory.db"

        with sqlite3.connect(DB_FILE) as source_db:
            with sqlite3.connect(backup_db) as target_db:
                source_db.backup(target_db)

        manifest = {
            "created_at": datetime.now().astimezone().isoformat(),
            "files": {}
        }

        for filename in copied_files:
            manifest["files"][filename] = calculate_hash(
                staging / filename
            )

        manifest["files"]["jarvis_memory.db"] = calculate_hash(
            backup_db
        )

        with open(staging / "manifest.json", "w", encoding="utf-8") as file:
            json.dump(manifest, file, indent=4, ensure_ascii=False)

        for filename, expected_hash in manifest["files"].items():
            if calculate_hash(staging / filename) != expected_hash:
                raise RuntimeError("Yedek dosya dogrulamasi basarisiz.")

        with sqlite3.connect(backup_db) as db:
            result = db.execute("PRAGMA integrity_check").fetchone()[0]

        if result != "ok":
            raise RuntimeError("Yedek veritabani butunluk kontrolu basarisiz.")

        staging.rename(target)

        print("YEDEK OLUŞTURULDU:", target.name)
        print("Dosya sayisi:", len(manifest["files"]))

        return target

    except Exception:
        shutil.rmtree(staging, ignore_errors=True)
        raise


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
    if (
        not isinstance(backup_name, str)
        or not backup_name.startswith("backup_")
        or Path(backup_name).name != backup_name
    ):
        print("Gecersiz yedek adi.")
        return False

    backup = BACKUP_DIR / backup_name

    if not backup.is_dir() or backup.is_symlink():
        print("Gecersiz yedek klasoru.")
        return False

    manifest_file = backup / "manifest.json"

    if not manifest_file.is_file():
        print("Yedek manifest dosyasi bulunamadi.")
        return False

    try:
        with open(manifest_file, encoding="utf-8") as file:
            manifest = json.load(file)

        files = manifest.get("files")

        if not isinstance(files, dict) or "jarvis_memory.db" not in files:
            print("Gecersiz yedek manifesti.")
            return False

        for filename, expected_hash in files.items():
            if (
                not isinstance(filename, str)
                or Path(filename).name != filename
                or filename in ("", ".", "..")
            ):
                print("Gecersiz dosya adi:", filename)
                return False

            if (
                not isinstance(expected_hash, str)
                or len(expected_hash) != 64
                or any(c not in "0123456789abcdef" for c in expected_hash)
            ):
                print("Gecersiz dosya ozeti:", filename)
                return False

            file_path = backup / filename

            if not file_path.is_file() or file_path.is_symlink():
                print("Eksik veya gecersiz dosya:", filename)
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


def restore_backup(backup_name):
    required_files = [
        "main.py",
        "memory.py",
        "permissions.py",
        "error_handler.py",
        "backup_manager.py",
        ".gitignore",
        "jarvis_memory.json",
        "jarvis_memory.db",
    ]

    if (
        not backup_name.startswith("backup_")
        or Path(backup_name).name != backup_name
    ):
        print("Gecersiz yedek adi.")
        return False

    backup = BACKUP_DIR / backup_name

    if not verify_backup(backup_name):
        print("Yedek dogrulanamadi. Geri yukleme iptal edildi.")
        return False

    try:
        with open(backup / "manifest.json", encoding="utf-8") as file:
            manifest = json.load(file)

        for filename in required_files:
            if filename not in manifest["files"]:
                print("Yedekte gerekli dosya yok:", filename)
                return False

            if not (backup / filename).is_file():
                print("Yedek dosyasi bulunamadi:", filename)
                return False

    except Exception as error:
        print("Yedek hazirlik hatasi:", type(error).__name__)
        return False

    staging = prepare_restore(backup_name)

    if staging is None:
        print("Gecici hazirlik basarisiz. Geri yukleme iptal edildi.")
        return False

    print("\nGERI YUKLEME UYARISI")
    print("Mevcut JARVIS dosyalari degistirilecek.")
    print("Islemden once mevcut sistem yedeklenecek.")
    print("Geri yuklenecek yedek:", backup_name)

    approval = input("Devam etmek icin evet yaz: ").strip()

    if approval != "evet":
        print("Geri yukleme iptal edildi.")
        shutil.rmtree(staging, ignore_errors=True)
        print("Gecici hazirlik klasoru temizlendi.")
        return False

    safety_backup = None

    try:
        print("\nMevcut sistem yedekleniyor...")
        safety_backup = create_backup()

        print("Geri yukleme baslatiliyor...")

        for filename in required_files:
            source = staging / filename
            destination = BASE_DIR / filename

            shutil.copy2(source, destination)

        with sqlite3.connect(DB_FILE) as db:
            result = db.execute(
                "PRAGMA integrity_check"
            ).fetchone()[0]

        if result != "ok":
            raise RuntimeError("Geri yuklenen veritabani bozuk.")

        print("GERI YUKLEME BASARILI.")
        print("Mevcut sistemin koruma yedegi:", safety_backup.name)
        print("Degisikliklerin uygulanmasi icin JARVIS'i yeniden baslatin.")
        return True

    except Exception as error:
        print("Geri yukleme hatasi:", type(error).__name__)
        print("Onceki sistem geri getirilmeye calisiliyor.")

        if safety_backup is not None:
            try:
                for filename in required_files:
                    shutil.copy2(
                        safety_backup / filename,
                        BASE_DIR / filename
                    )

                print("ONCEKI SISTEM GERI YUKLENDI.")

            except Exception as rollback_error:
                print(
                    "KRITIK: Geri donus hatasi:",
                    type(rollback_error).__name__
                )
                print("Koruma yedegi:", safety_backup.name)

        return False

    finally:
        shutil.rmtree(staging, ignore_errors=True)


def prepare_restore(backup_name):
    required_files = [
        "main.py",
        "memory.py",
        "permissions.py",
        "error_handler.py",
        "backup_manager.py",
        ".gitignore",
        "jarvis_memory.json",
        "jarvis_memory.db",
    ]

    if not verify_backup(backup_name):
        print("Yedek dogrulanamadi.")
        return None

    backup = BACKUP_DIR / backup_name
    staging = BACKUP_DIR / (
        f"restore_staging_{backup_name}_"
        f"{datetime.now().strftime('%Y%m%d_%H%M%S_%f')}"
    )

    if staging.exists():
        print("Gecici hazirlik klasoru zaten mevcut.")
        return None

    try:
        staging.mkdir()

        for filename in required_files:
            source = backup / filename

            if not source.is_file():
                raise FileNotFoundError(filename)

            destination = staging / filename
            shutil.copy2(source, destination)

        for filename in required_files:
            if calculate_hash(staging / filename) != calculate_hash(
                backup / filename
            ):
                raise RuntimeError("Gecici dosya dogrulamasi basarisiz.")

        with sqlite3.connect(staging / "jarvis_memory.db") as db:
            result = db.execute("PRAGMA integrity_check").fetchone()[0]

        if result != "ok":
            raise RuntimeError("Gecici veritabani bozuk.")

        print("GERI YUKLEME HAZIRLIGI BASARILI.")
        print("Gecici klasor:", staging.name)
        return staging

    except Exception as error:
        print("Hazirlik hatasi:", type(error).__name__)
        shutil.rmtree(staging, ignore_errors=True)
        return None
