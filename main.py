from datetime import datetime

from memory import (
    load_memory,
    add_note,
    show_memory,
    add_task,
    show_tasks,
    complete_task,
    edit_task,
    delete_task,
    search_notes,
    search_tasks,
    show_categories,
    show_upcoming_tasks,
    show_overdue_tasks,
    show_daily_summary
)

from permissions import request_permission
from error_handler import log_error
from backup_manager import create_backup, list_backups, verify_backup, restore_backup
import sqlite3

VERSION = "0.9"


def show_welcome():
    print("=" * 45)
    print("       JARVIS KİŞİSEL ASİSTAN")
    print("          Sürüm", VERSION)
    print("=" * 45)
    print("Yardım: yardim")
    print("Hafıza: hafiza")
    print("Not ekle: not ekle: metin | kategori")
    print("Not ara: not ara: kelime")
    print("Görev ekle: gorev ekle: metin | kategori | tarih | oncelik")
    print("Görevleri listele: gorevler")
    print("Bekleyenler: bekleyenler")
    print("Tamamlananlar: tamamlananlar")
    print("Görev düzenle: gorev duzenle: ID | başlık | kategori | tarih | öncelik")
    print("Görev sil: gorev sil: ID")
    print("Yaklaşanlar: yaklasanlar")
    print("Günlük özet: gunluk_ozet")
    print("Gecikenler: gecikenler")
    print("Görev ara: gorev ara: kelime")
    print("Kategoriler: kategori listele")
    print("Yedek oluştur: yedek olustur")
    print("Yedekleri listele: yedekler")
    print("Yedek doğrula: yedek dogrula: YEDEK_ADI")
    print("Yedekten geri yükle: yedek geri yukle: YEDEK_ADI")
    print("Çıkış: cikis")
    print("=" * 45)


def split_content(text):
    parts = text.split("|")
    content = parts[0].strip()
    category = parts[1].strip() if len(parts) > 1 else "genel"
    if not category:
        category = "genel"
    return content, category


def process_command(command, memory):
    from core.cli_bridge import handle_core_command
    if handle_core_command(command):
        return True
    command = command.strip()
    lower = command.lower()

    if lower == "yardim":
        show_welcome()

    elif lower == "saat":
        print("Saat:", datetime.now().strftime("%H:%M:%S"))

    elif lower == "tarih":
        print("Tarih:", datetime.now().strftime("%d.%m.%Y"))

    elif lower == "hafiza":
        if request_permission("read_memory"):
            show_memory(memory)

    elif lower.startswith("not ekle:"):
        content, category = split_content(command[len("not ekle:"):])
        if content and request_permission("add_note"):
            add_note(memory, content, category)
            print("Not kaydedildi. Kategori:", category)
        elif not content:
            print("Not metni boş olamaz.")

    elif lower.startswith("gorev ekle:"):
        parts = command[len("gorev ekle:"):].split("|")
        task = parts[0].strip()
        category = parts[1].strip() if len(parts) > 1 else "genel"
        due_date = parts[2].strip() if len(parts) > 2 else None
        priority = parts[3].strip().lower() if len(parts) > 3 else "normal"

        if not category:
            category = "genel"
        if not due_date:
            due_date = None

        if not task:
            print("Görev metni boş olamaz.")
        elif request_permission("add_task"):
            if add_task(memory, task, category, due_date, priority):
                print("Görev kaydedildi.")
                print("Kategori:", category)
                print("Son tarih:", due_date or "Belirtilmedi")
                print("Öncelik:", priority)

    elif lower.startswith("not ara:"):
        keyword = command[len("not ara:"):].strip()
        if keyword and request_permission("search_notes"):
            search_notes(memory, keyword)
        else:
            print("Arama kelimesi boş olamaz.")

    elif lower.startswith("gorev ara:"):
        keyword = command[len("gorev ara:"):].strip()
        if keyword and request_permission("search_tasks"):
            search_tasks(memory, keyword)
        else:
            print("Arama kelimesi boş olamaz.")

    elif lower == "kategori listele":
        if request_permission("list_categories"):
            show_categories(memory)

    elif lower == "gorevler":
        if request_permission("read_tasks"):
            show_tasks(memory)

    elif lower == "bekleyenler":
        if request_permission("read_tasks"):
            show_tasks(memory, "pending")

    elif lower == "tamamlananlar":
        if request_permission("read_tasks"):
            show_tasks(memory, "completed")

    elif lower == "yaklasanlar":
        if request_permission("read_upcoming_tasks"):
            show_upcoming_tasks(memory)

    elif lower == "gecikenler":
        if request_permission("read_overdue_tasks"):
            show_overdue_tasks(memory)

    elif lower == "gunluk_ozet":
        if request_permission("read_daily_summary"):
            show_daily_summary(memory)

    elif lower.startswith("gorev duzenle:"):
        try:
            parts = command.split(":", 1)[1].split("|")
            if len(parts) != 5:
                print("Kullanım: gorev duzenle: ID | başlık | kategori | tarih | öncelik")
            else:
                task_id = int(parts[0].strip())
                title = parts[1].strip()
                category = parts[2].strip()
                due_date = parts[3].strip().lower()
                priority = parts[4].strip().lower()

                if request_permission("edit_task"):
                    edit_task(
                        memory,
                        task_id,
                        title=None if title == "-" else title,
                        category=None if category == "-" else category,
                        due_date=due_date,
                        priority=None if priority == "-" else priority
                    )
        except ValueError:
            print("Görev ID sayısal olmalıdır.")

    elif lower.startswith("gorev sil:"):
        try:
            task_id = int(command.split(":", 1)[1].strip())
            if request_permission("delete_task"):
                delete_task(memory, task_id)
        except ValueError:
            print("Görev ID sayısal olmalıdır.")

    elif lower.startswith("tamamla:"):
        try:
            number = int(command.split(":", 1)[1].strip())
            if request_permission("complete_task"):
                complete_task(memory, number)
        except ValueError:
            print("Geçerli bir görev numarası yaz.")


    elif lower == "yedek olustur":
        if request_permission("create_backup"):
            create_backup()

    elif lower == "yedekler":
        if request_permission("list_backups"):
            list_backups()

    elif lower.startswith("yedek dogrula:"):
        backup_name = command.split(":", 1)[1].strip()
        if not backup_name:
            print("Yedek adı boş olamaz.")
        elif request_permission("verify_backup"):
            verify_backup(backup_name)

    elif lower.startswith("yedek geri yukle:"):
        backup_name = command.split(":", 1)[1].strip()
        if not backup_name:
            print("Yedek adı boş olamaz.")
        elif request_permission("restore_backup"):
            restore_backup(backup_name)

    elif lower == "cikis":
        return False

    else:
        print("Bu komutu henüz tanımıyorum. yardim yazabilirsin.")

    return True


def main():
    try:
        memory = load_memory()
    except sqlite3.Error as error:
        log_error(error, "main", "database_startup", "CRITICAL")
        print("JARVIS veritabanına erişemedi. Sistem güvenli şekilde durduruldu.")
        return
    except Exception as error:
        log_error(error, "main", "startup", "CRITICAL")
        print("JARVIS başlatılamadı. Hata günlüğünü kontrol edin.")
        return

    show_welcome()

    running = True
    while running:
        try:
            command = input("\nSen: ")
            running = process_command(command, memory)

        except KeyboardInterrupt:
            print("\nKapatma isteği alındı.")
            break

        except EOFError:
            print("\nGiriş sona erdi.")
            break

        except sqlite3.Error as error:
            log_error(error, "main", "database_operation", "ERROR")
            print("Veritabanı işlemi başarısız oldu. Hata kaydedildi.")

        except Exception as error:
            log_error(error, "main", "command_processing", "ERROR")
            print("Beklenmeyen bir hata oluştu. Ayrıntılar hata günlüğüne kaydedildi.")

    print("JARVIS kapatılıyor.")


if __name__ == "__main__":
    main()
