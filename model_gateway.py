"""JARVIS model gateway: yapay zeka saglayicilarini ortak arayuzden kullanir."""

import os
import time
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"

DEFAULT_PROVIDER = "gemini"
DEFAULT_GEMINI_MODEL = "gemini-3.8-flash"
RETRY_DELAYS = (5, 15, 30)


def load_api_key(name):
    """API anahtarini ortam degiskeninden veya .env dosyasindan okur."""
    value = os.environ.get(name)
    if value:
        return value.strip()

    if not ENV_FILE.is_file():
        return None

    for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if line.startswith(name + "="):
            value = line.split("=", 1)[1].strip()
            if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
                value = value[1:-1]
            return value or None

    return None


def generate_response(prompt, provider=DEFAULT_PROVIDER, model=None):
    """Secilen saglayicidan yanit ister; otomatik saglayici gecisi yapmaz."""
    if not isinstance(prompt, str) or not prompt.strip():
        return {"success": False, "error": "Istek metni bos olamaz."}

    if provider == "local":
        return {
            "success": False,
            "error": "Yerel model baglantisi henuz kurulmadı."
        }

    if provider != "gemini":
        return {
            "success": False,
            "error": "Bilinmeyen model saglayicisi. Otomatik gecis yapilmadi."
        }

    api_key = load_api_key("GEMINI_API_KEY")
    if not api_key:
        return {"success": False, "error": "Gemini API anahtari bulunamadi."}

    client = None
    selected_model = model or DEFAULT_GEMINI_MODEL

    try:
        from google import genai
        client = genai.Client(api_key=api_key)

        for attempt in range(len(RETRY_DELAYS) + 1):
            try:
                response = client.models.generate_content(
                    model=selected_model,
                    contents=prompt.strip()
                )

                answer = response.text
                if not answer:
                    return {
                        "success": False,
                        "error": "Model bos yanit verdi."
                    }

                return {
                    "success": True,
                    "provider": "gemini",
                    "model": selected_model,
                    "response": answer
                }

            except Exception as error:
                code = getattr(error, "code", None)

                if code == 503 and attempt < len(RETRY_DELAYS):
                    delay = RETRY_DELAYS[attempt]
                    print(
                        f"Gemini gecici olarak yogun. "
                        f"{delay} saniye sonra tekrar denenecek "
                        f"({attempt + 1}/{len(RETRY_DELAYS)})."
                    )
                    time.sleep(delay)
                    continue

                return {
                    "success": False,
                    "error": (
                        f"Gemini istegi basarisiz. "
                        f"Hata: {type(error).__name__}, "
                        f"kod: {code or 'bilinmiyor'}"
                    )
                }

    except Exception as error:
        return {
            "success": False,
            "error": "Gemini baglantisi baslatilamadi: " + type(error).__name__
        }

    finally:
        if client is not None:
            client.close()
