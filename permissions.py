ACTIONS = {
    "read_tasks": "A",
    "read_memory": "A",
    "read_notes": "A",
    "search_notes": "A",
    "search_tasks": "A",
    "list_categories": "A",
    "read_upcoming_tasks": "A",
    "read_overdue_tasks": "A",
    "read_daily_summary": "A",

    "add_task": "B",
    "add_note": "B",
    "complete_task": "B",
    "edit_task": "B",
    "create_backup": "B",
    "list_backups": "A",
    "verify_backup": "A",
    "restore_backup": "D",

    "modify_calendar": "C",
    "send_message": "C",
    "send_email": "C",

    "delete_file": "D",
    "delete_task": "D",
    "make_purchase": "D",
    "change_security_settings": "D",
    "manage_agent_lifecycle": "C",

    "unauthorized_access": "E",
    "steal_data": "E",
    "bypass_security": "E"
}

LEVEL_NAMES = {
    "A": "Bilgi",
    "B": "Rutin",
    "C": "Önemli",
    "D": "Kritik",
    "E": "Yasak"
}


def check_permission(action, approved=False):
    level = ACTIONS.get(action)

    if level is None:
        return {
            "allowed": False,
            "approval_required": False,
            "message": "Tanımlanmamış işlem. Erişim reddedildi."
        }

    if level == "E":
        return {
            "allowed": False,
            "approval_required": False,
            "message": "Yasak işlem. Erişim reddedildi."
        }

    if level in ("C", "D") and not approved:
        return {
            "allowed": False,
            "approval_required": True,
            "message": LEVEL_NAMES[level] + " işlem için kullanıcı onayı gerekli."
        }

    return {
        "allowed": True,
        "approval_required": False,
        "message": "İşleme izin verildi."
    }


def request_permission(action):
    result = check_permission(action)

    if result["allowed"]:
        return True

    if result["approval_required"]:
        print(result["message"])
        answer = input("Bu işlemi onaylıyor musun? (evet/hayır): ")

        if answer.strip().lower() == "evet":
            result = check_permission(action, approved=True)

            if result["allowed"]:
                print("Onay alındı.")
                return True

        print("İşlem iptal edildi.")
        return False

    print(result["message"])
    return False
