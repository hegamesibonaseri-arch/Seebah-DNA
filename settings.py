"""Persistent settings for Seebah DNA: AI backend, endpoints, and key storage.

Every setting resolves from the environment first and the `.env` file next to
the app second, so a frozen build can be reconfigured without touching code.

Kept free of Tkinter so it can be imported and tested headlessly.
"""

import os
import sys

try:
    from build_secrets import BUNDLED_GEMINI_API_KEY
except ImportError:
    BUNDLED_GEMINI_API_KEY = ""

APP_VERSION = "1.1.2"

ENV_KEY_NAME = "GEMINI_API_KEY"

# Local / OpenAI-compatible assistant settings (Ollama, LM Studio, llama.cpp,
# OpenRouter, vLLM...). Backend: auto | local | gemini | offline.
AI_BACKEND_ENV = "SEEBAH_AI_BACKEND"
AI_BASE_URL_ENV = "SEEBAH_AI_BASE_URL"
AI_MODEL_ENV = "SEEBAH_AI_MODEL"
AI_KEY_ENV = "SEEBAH_AI_API_KEY"
AI_TIMEOUT_ENV = "SEEBAH_AI_TIMEOUT"

DEFAULT_LOCAL_BASE_URL = "http://127.0.0.1:11434/v1"  # Ollama's OpenAI-compatible API
DEFAULT_LOCAL_MODEL = "llama3.2:3b"
DEFAULT_GEMINI_TIMEOUT_S = 90.0
DEFAULT_LOCAL_TIMEOUT_S = 300.0  # CPU inference on a 3B model is slow
VALID_AI_BACKENDS = ("auto", "local", "gemini", "offline")


def app_base_dir() -> str:
    """Directory to read/write `.env` in (next to the frozen exe, else the repo)."""
    if getattr(sys, "frozen", False):
        return os.path.dirname(os.path.abspath(sys.executable))
    return os.path.dirname(os.path.abspath(__file__))


def env_file_path() -> str:
    return os.path.join(app_base_dir(), ".env")


def strip_wrapping_quotes(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] and value[0] in ("'", '"'):
        return value[1:-1]
    return value


def sanitize_api_key(key: str) -> str:
    """Normalise a user-entered API key (no whitespace/newlines/wrapping quotes)."""
    return strip_wrapping_quotes(str(key or "").replace("\r", "").replace("\n", ""))


def read_env_key(path: str) -> str:
    """Read GEMINI_API_KEY from a .env file; empty string when absent/unreadable."""
    if not os.path.exists(path):
        return ""
    try:
        with open(path, "r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if stripped.startswith(ENV_KEY_NAME + "="):
                    val = sanitize_api_key(stripped.split("=", 1)[1])
                    if val:
                        return val
    except OSError:
        pass
    return ""


def read_env_value(name: str, path: str | None = None) -> str:
    """Read one KEY=value pair from the `.env` file (empty string when absent)."""
    target = path or env_file_path()
    if not os.path.exists(target):
        return ""
    try:
        with open(target, "r", encoding="utf-8") as f:
            for line in f:
                stripped = line.strip()
                if not stripped or stripped.startswith("#") or "=" not in stripped:
                    continue
                key, value = stripped.split("=", 1)
                if key.strip() == name:
                    return sanitize_api_key(value)
    except OSError:
        pass
    return ""


def get_setting(name: str, default: str = "") -> str:
    """Environment variable first, then `.env`, then `default`."""
    env_value = os.environ.get(name, "").strip()
    if env_value:
        return env_value
    return read_env_value(name) or default


def ai_backend() -> str:
    value = get_setting(AI_BACKEND_ENV, "auto").lower()
    return value if value in VALID_AI_BACKENDS else "auto"


def ai_base_url() -> str:
    return get_setting(AI_BASE_URL_ENV, "").strip()


def ai_model() -> str:
    return get_setting(AI_MODEL_ENV, "").strip()


def ai_api_key() -> str:
    return sanitize_api_key(get_setting(AI_KEY_ENV, ""))


def ai_timeout_s(default: float = DEFAULT_LOCAL_TIMEOUT_S) -> float:
    raw = get_setting(AI_TIMEOUT_ENV, "")
    if raw:
        try:
            value = float(raw)
            if value > 0:
                return value
        except ValueError:
            pass
    return default


def load_saved_api_key() -> str:
    """Resolve the Gemini key: environment variable, then .env, then bundled build key.

    The environment variable wins so a user (or CI) can override a stale saved
    key without editing files next to the executable.
    """
    env_value = sanitize_api_key(os.environ.get(ENV_KEY_NAME, ""))
    if env_value:
        return env_value
    saved = read_env_key(env_file_path())
    if saved:
        return saved
    return BUNDLED_GEMINI_API_KEY


def write_private_file(path: str, text: str) -> None:
    """Write a file readable only by the current user where the OS allows it."""
    flags = os.O_WRONLY | os.O_CREAT | os.O_TRUNC
    fd = os.open(path, flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(text)
    try:
        os.chmod(path, 0o600)
    except OSError:
        pass  # e.g. Windows/FAT where POSIX modes are not meaningful


def save_settings(values: dict[str, str], path: str | None = None) -> str:
    """Merge KEY=value pairs into the `.env` file, preserving unrelated lines.

    Empty values remove the key, which is how a user falls back to defaults.
    """
    target = path or env_file_path()
    existing: list[str] = []
    if os.path.exists(target):
        try:
            with open(target, "r", encoding="utf-8") as f:
                existing = f.read().splitlines()
        except OSError:
            existing = []

    wanted = {k: sanitize_api_key(v) for k, v in values.items()}
    written: set[str] = set()
    lines: list[str] = []
    for line in existing:
        stripped = line.strip()
        if stripped and not stripped.startswith("#") and "=" in stripped:
            key = stripped.split("=", 1)[0].strip()
            if key in wanted:
                if wanted[key]:
                    lines.append(f"{key}={wanted[key]}")
                written.add(key)
                continue
        lines.append(line)
    for key, value in wanted.items():
        if key not in written and value:
            lines.append(f"{key}={value}")

    write_private_file(target, "\n".join(lines).rstrip("\n") + "\n")
    return target


def save_api_key_to_env(key: str, path: str | None = None) -> str:
    """Persist the API key to a private .env file.

    The value is written raw (not repr()) so quotes inside a key survive a
    round-trip; the loader only strips wrapping quotes.
    """
    clean_key = sanitize_api_key(key)
    if not clean_key:
        raise ValueError("API key is empty.")
    target = path or env_file_path()
    write_private_file(target, f"{ENV_KEY_NAME}={clean_key}\n")
    return target
