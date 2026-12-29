from datetime import datetime

from memory import (
    load_memory,
    add_note,
    show_memory,
    add_task,
    show_tasks,
    complete_task,
    search_notes,
    search_tasks,
    show_categories
)

from permissions import request_permission

VERSION = "0.5"


def show_welcome():
    print("=" * 40)
    print("       JARVIS KİŞİSEL ASİSTAN")
    print("          Sürüm", VERSION)
    print("=" * 40)
    print("Sistem hazır.")
    print("Yardım için: yardim")
    print("Hafıza için: hafiza")
    print("Görev ekle: gorev ekle: metin | kategori")
    print("Not ekle: not ekle: metin | kategori")
    print("Not ara: not ara: kelime")
    print("Görev ara: gorev ara: kelime")
    print("Kategoriler: kategori listele")
    print("Çıkış için: cikis")
    print("=" * 40)


def split_content(text):
    parts = text.split("|", 1)
    content = parts[0].strip()
    category = parts[1].strip() if len(parts) > 1 else "genel"

    if not category:
        category = "genel"

    return content, category


def process_command(command, memory):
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
        content, category = split_content(command[len("gorev ekle:"):])

        if content and request_permission("add_task"):
            add_task(memory, content, category)
            print("Görev kaydedildi. Kategori:", category)
        elif not content:
            print("Görev metni boş olamaz.")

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

    elif lower.startswith("tamamla:"):
        try:
            number = int(command.split(":", 1)[1].strip())

            if request_permission("complete_task"):
                complete_task(memory, number)

        except ValueError:
            print("Geçerli bir görev numarası yaz.")

    elif lower == "cikis":
        return False

    else:
        print("Bu komutu henüz tanımıyorum.")

    return True


def main():
    memory = load_memory()
    show_welcome()

    running = True

    while running:
        command = input("\nSen: ")
        running = process_command(command, memory)

    print("JARVIS kapatılıyor.")


if __name__ == "__main__":
    main()
