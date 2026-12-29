from datetime import datetime
from pathlib import Path
import traceback

BASE_DIR = Path(__file__).resolve().parent
LOG_DIR = BASE_DIR / "logs"
ERROR_LOG = LOG_DIR / "jarvis_errors.log"


def log_error(error, module="unknown",
              action="unknown", severity="ERROR"):

    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)

        error_type = type(error).__name__

        frames = traceback.extract_tb(error.__traceback__)
        location = "unknown"

        if frames:
            last = frames[-1]
            location = (
                f"{Path(last.filename).name}:"
                f"{last.lineno} in {last.name}"
            )

        timestamp = datetime.now().astimezone().isoformat()

        entry = (
            f"[{timestamp}] "
            f"[{severity}] "
            f"[{module}] "
            f"[{action}] "
            f"Type={error_type} "
            f"Location={location}\n"
        )

        with ERROR_LOG.open("a", encoding="utf-8") as file:
            file.write(entry)

        return True

    except Exception:
        return False


def log_event(module, action, status="INFO"):
    try:
        LOG_DIR.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().astimezone().isoformat()

        entry = (
            f"[{timestamp}] "
            f"[{status}] "
            f"[{module}] "
            f"[{action}]\n"
        )

        with ERROR_LOG.open("a", encoding="utf-8") as file:
            file.write(entry)

        return True

    except Exception:
        return False
