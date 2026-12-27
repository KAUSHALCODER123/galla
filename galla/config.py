"""The only place that reads the environment."""
import os
from dataclasses import dataclass
from pathlib import Path

LOCAL_DATABASE = "postgresql://postgres:postgres@127.0.0.1:54329/galla"


@dataclass(frozen=True)
class LiveCalls:
    """Sarvam Voice Agents. Its key is not the one the other Sarvam APIs use."""

    api_key: str
    org: str
    workspace: str
    agent: str
    version: int


@dataclass(frozen=True)
class Config:
    database_url: str
    mock_sarvam: bool
    sarvam_api_key: str
    daily_spend_limit_paise: int
    secure_cookies: bool
    live_calls: LiveCalls | None = None
    month_agent: str = ""  # the id that `python -m galla month-agent` prints


def _read_env_file(path: Path) -> None:
    if not path.exists():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        name, found, value = line.partition("=")
        if found and not name.lstrip().startswith("#") and value.strip():
            os.environ.setdefault(name.strip(), value.strip())


def _live_calls() -> LiveCalls | None:
    names = ("API_KEY", "ORG_ID", "WORKSPACE_ID", "AGENT_ID", "VERSION")
    key, org, workspace, agent, version = (os.environ.get(f"VOICE_AGENTS_{name}", "") for name in names)
    return LiveCalls(key, org, workspace, agent, int(version)) if key and org and workspace and agent and version else None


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
        live_calls=None if mock else _live_calls(),
        month_agent=os.environ.get("MONTH_AGENT_ID", ""),
    )
