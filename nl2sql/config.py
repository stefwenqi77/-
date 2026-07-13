import os
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
DEFAULT_ENV_PATH = PROJECT_ROOT / ".env"


def load_env_file(path: str | Path = DEFAULT_ENV_PATH) -> None:
    env_path = Path(path)
    if not env_path.exists():
        return

    for raw_line in env_path.read_text(encoding="utf-8").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        key = key.strip()
        value = value.strip().strip('"').strip("'")
        os.environ.setdefault(key, value)


def deepseek_api_key() -> str | None:
    load_env_file()
    return os.environ.get("DEEPSEEK_API_KEY")


def deepseek_model() -> str:
    load_env_file()
    model = os.environ.get("DEEPSEEK_MODEL", "deepseek-v4-flash").strip()
    aliases = {
        "v4pro": "deepseek-v4-pro",
        "v4-pro": "deepseek-v4-pro",
        "pro": "deepseek-v4-pro",
        "deepseek-v4pro": "deepseek-v4-pro",
        "v4flash": "deepseek-v4-flash",
        "v4-flash": "deepseek-v4-flash",
        "flash": "deepseek-v4-flash",
        "deepseek-v4flash": "deepseek-v4-flash",
    }
    return aliases.get(model.lower(), model)
