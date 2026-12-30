"""JARVIS Multi-Model Gateway."""

import os
import json
import time
import urllib.request
import urllib.error
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent
ENV_FILE = BASE_DIR / ".env"

DEFAULT_PROVIDER = "gemini"
DEFAULT_MODELS = {
    "gemini": "gemini-3.8-flash",
    "openai": "gpt-4.1-mini",
    "anthropic": "claude-sonnet-4-5",
    "local": "qwen2.5:7b",
}

DEFAULT_TIMEOUT = 90


def load_api_key(name):
    value = os.environ.get(name)
    if value:
        return value.strip()

    if not ENV_FILE.is_file():
        return None

    for line in ENV_FILE.read_text(
        encoding="utf-8"
    ).splitlines():
        line = line.strip()

        if not line or line.startswith("#"):
            continue

        if line.startswith(name + "="):
            value = line.split("=", 1)[1].strip()

            if len(value) >= 2 and value[0] == value[-1]:
                if value[0] in ("'", '"'):
                    value = value[1:-1]

            return value or None

    return None


def available_providers():
    providers = []

    if load_api_key("GEMINI_API_KEY"):
        providers.append("gemini")

    if load_api_key("OPENAI_API_KEY"):
        providers.append("openai")

    if load_api_key("ANTHROPIC_API_KEY"):
        providers.append("anthropic")

    providers.append("local")

    return providers


def _http_json(url, payload, headers=None, timeout=DEFAULT_TIMEOUT):
    data = json.dumps(payload).encode("utf-8")

    request_headers = {
        "Content-Type": "application/json",
    }

    if headers:
        request_headers.update(headers)

    request = urllib.request.Request(
        url,
        data=data,
        headers=request_headers,
        method="POST",
    )

    with urllib.request.urlopen(
        request,
        timeout=timeout,
    ) as response:
        return json.loads(response.read().decode("utf-8"))


def _generate_gemini(prompt, model, system, timeout):
    api_key = load_api_key("GEMINI_API_KEY")

    if not api_key:
        raise RuntimeError("Gemini API anahtari bulunamadi.")

    from google import genai

    client = genai.Client(api_key=api_key)

    try:
        contents = prompt

        if system:
            contents = (
                "SISTEM TALIMATI:\n"
                + system
                + "\n\nKULLANICI ISTEGI:\n"
                + prompt
            )

        response = client.models.generate_content(
            model=model,
            contents=contents,
        )

        answer = response.text

        if not answer:
            raise RuntimeError("Gemini bos yanit verdi.")

        return answer

    finally:
        client.close()


def _generate_openai(prompt, model, system, timeout):
    api_key = load_api_key("OPENAI_API_KEY")

    if not api_key:
        raise RuntimeError("OpenAI API anahtari bulunamadi.")

    messages = []

    if system:
        messages.append({
            "role": "system",
            "content": system,
        })

    messages.append({
        "role": "user",
        "content": prompt,
    })

    result = _http_json(
        "https://api.openai.com/v1/chat/completions",
        {
            "model": model,
            "messages": messages,
        },
        {
            "Authorization": "Bearer " + api_key,
        },
        timeout,
    )

    answer = result["choices"][0]["message"]["content"]

    if not answer:
        raise RuntimeError("OpenAI bos yanit verdi.")

    return answer


def _generate_anthropic(prompt, model, system, timeout):
    api_key = load_api_key("ANTHROPIC_API_KEY")

    if not api_key:
        raise RuntimeError("Anthropic API anahtari bulunamadi.")

    result = _http_json(
        "https://api.anthropic.com/v1/messages",
        {
            "model": model,
            "max_tokens": 4096,
            "system": system or "",
            "messages": [
                {
                    "role": "user",
                    "content": prompt,
                }
            ],
        },
        {
            "x-api-key": api_key,
            "anthropic-version": "2023-06-01",
        },
        timeout,
    )

    answer = "".join(
        item.get("text", "")
        for item in result.get("content", [])
        if item.get("type") == "text"
    )

    if not answer:
        raise RuntimeError("Anthropic bos yanit verdi.")

    return answer


def _generate_local(prompt, model, system, timeout):
    base_url = os.environ.get(
        "OLLAMA_URL",
        "http://127.0.0.1:11434",
    ).rstrip("/")

    messages = []

    if system:
        messages.append({
            "role": "system",
            "content": system,
        })

    messages.append({
        "role": "user",
        "content": prompt,
    })

    result = _http_json(
        base_url + "/api/chat",
        {
            "model": model,
            "messages": messages,
            "stream": False,
        },
        timeout=timeout,
    )

    answer = result.get("message", {}).get("content")

    if not answer:
        raise RuntimeError("Yerel model bos yanit verdi.")

    return answer


PROVIDERS = {
    "gemini": _generate_gemini,
    "openai": _generate_openai,
    "anthropic": _generate_anthropic,
    "local": _generate_local,
}


def generate_response(
    prompt,
    provider=DEFAULT_PROVIDER,
    model=None,
    fallback=True,
    system=None,
    timeout=DEFAULT_TIMEOUT,
):
    """Model secimi, yanit uretimi ve alternatif saglayici gecisi."""

    if not isinstance(prompt, str) or not prompt.strip():
        return {
            "success": False,
            "error": "Istek metni bos olamaz.",
        }

    if provider not in PROVIDERS:
        return {
            "success": False,
            "error": "Bilinmeyen model saglayicisi.",
        }

    if not isinstance(timeout, (int, float)) or timeout <= 0:
        return {
            "success": False,
            "error": "Gecersiz zaman asimi.",
        }

    chain = [provider]

    if fallback:
        configured = os.environ.get(
            "JARVIS_MODEL_FALLBACKS",
            "gemini,openai,anthropic,local",
        )

        for item in configured.split(","):
            name = item.strip().lower()

            if name in PROVIDERS and name not in chain:
                chain.append(name)

    failures = []

    for selected_provider in chain:
        selected_model = (
            model
            if selected_provider == provider and model
            else os.environ.get(
                selected_provider.upper() + "_MODEL",
                DEFAULT_MODELS[selected_provider],
            )
        )

        started = time.time()

        try:
            answer = PROVIDERS[selected_provider](
                prompt.strip(),
                selected_model,
                system,
                timeout,
            )

            return {
                "success": True,
                "provider": selected_provider,
                "model": selected_model,
                "response": answer,
                "duration": round(time.time() - started, 3),
                "fallback_used": selected_provider != provider,
                "previous_failures": failures,
            }

        except Exception as error:
            failures.append({
                "provider": selected_provider,
                "error": type(error).__name__,
            })

    return {
        "success": False,
        "error": "Tum model saglayicilari basarisiz oldu.",
        "failures": failures,
    }


def generate_with_fallback(prompt, provider=DEFAULT_PROVIDER, **kwargs):
    return generate_response(
        prompt,
        provider=provider,
        fallback=True,
        **kwargs,
    )


def model_status():
    return {
        "default_provider": DEFAULT_PROVIDER,
        "available_providers": available_providers(),
        "models": DEFAULT_MODELS.copy(),
    }
