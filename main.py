from datetime import datetime
from memory import load_memory, add_note, show_memory, add_task, show_tasks, complete_task

VERSION = "0.3"

def show_welcome():
    print("=" * 40)
    print("       JARVIS KİŞİSEL ASİSTAN")
    print("          Sürüm", VERSION)
    print("=" * 40)
    print("Sistem hazır.")
    print("Yardım için: yardim")
    print("Hafıza için: hafiza")
    print("Görev eklemek için: gorev ekle: metin")
    print("Görevleri görmek için: gorevler")
    print("Çıkış için: cikis")
    print("=" * 40)

def process_command(command, memory):
    command = command.strip()
    lower = command.lower()

    if lower == "yardim":
        print("Komutlar:")
        print("- saat")
        print("- tarih")
        print("- hafiza")
        print("- not ekle: metin")
        print("- gorev ekle: metin")
        print("- gorevler")
        print("- tamamla: numara")
        print("- cikis")

    elif lower == "saat":
        print("Saat:", datetime.now().strftime("%H:%M:%S"))

    elif lower == "tarih":
        print("Tarih:", datetime.now().strftime("%d.%m.%Y"))

    elif lower == "hafiza":
        show_memory(memory)

    elif lower.startswith("not ekle:"):
        note = command[len("not ekle:"):].strip()
        if note:
            add_note(memory, note)
            print("Not kaydedildi.")
        else:
            print("Not metni boş olamaz.")

    elif lower.startswith("gorev ekle:"):
        task = command[len("gorev ekle:"):].strip()
        if task:
            add_task(memory, task)
            print("Görev kaydedildi.")
        else:
            print("Görev metni boş olamaz.")

    elif lower == "gorevler":
        show_tasks(memory)

    elif lower.startswith("tamamla:"):
        try:
            number = int(command.split(":", 1)[1].strip())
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
