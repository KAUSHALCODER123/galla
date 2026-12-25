"""The only place that reads the environment."""
import os
from dataclasses import dataclass
from pathlib import Path

LOCAL_DATABASE = "postgresql://postgres:postgres@127.0.0.1:54329/galla"


@dataclass(frozen=True)
class Config:
    database_url: str
    mock_sarvam: bool
    sarvam_api_key: str
    daily_spend_limit_paise: int
    secure_cookies: bool


def _read_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        name, found, value = line.partition("=")
        if found and not name.lstrip().startswith("#") and value.strip():
            os.environ.setdefault(name.strip(), value.strip())


def load() -> Config:
    _read_env_file(Path(".env"))
    mock = os.environ.get("MOCK_SARVAM", "true").lower() != "false"
    key = os.environ.get("SARVAM_API_KEY", "")
    if not mock and not key:
        raise SystemExit("MOCK_SARVAM=false needs SARVAM_API_KEY. See README.md")
    return Config(
        database_url=os.environ.get("DATABASE_URL") or LOCAL_DATABASE,
        mock_sarvam=mock,
        sarvam_api_key=key,
        daily_spend_limit_paise=int(os.environ.get("DAILY_SPEND_LIMIT_RUPEES") or 100) * 100,
        secure_cookies=os.environ.get("COOKIE_SECURE", "").lower() == "true",
    )
