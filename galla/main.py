"""Wires the real parts together: uvicorn galla.main:app"""
from fastapi import FastAPI

from .api.app import with_services
from .api.session import Services, utc_now
from .config import Config, load
from .core.dates import shop_day
from .providers.agent import VoiceAgent
from .providers.base import MonthMaker, Provider, ProviderDown
from .providers.mock import MockMonthAgent, MockSarvam
from .providers.month_agent import MonthAgent
from .providers.sarvam import Sarvam
from .store.db import Database


def build(config: Config) -> FastAPI:
    db = Database(config.database_url)
    db.migrate()
    with db.accounts() as accounts:
        accounts.delete_old_voice(utc_now())

    def charge(paise: int, limit: int = config.daily_spend_limit_paise) -> None:
        with db.accounts() as accounts:
            if not accounts.spend(shop_day(utc_now()), paise, limit):
                raise ProviderDown("daily limit")

    def charge_extra(paise: int) -> None:
        """Live calls and monthly pages stop at three quarters of the day's money, so cards and bills can still be read."""
        charge(paise, config.daily_spend_limit_paise * 3 // 4)

    provider: Provider = MockSarvam() if config.mock_sarvam else Sarvam(config.sarvam_api_key, charge)
    live = config.live_calls
    agent = VoiceAgent(live.api_key, live.org, live.workspace, live.agent, live.version, charge_extra) if live else None
    month: MonthMaker | None = MockMonthAgent() if config.mock_sarvam else None
    if config.month_agent and not config.mock_sarvam:
        month = MonthAgent(config.sarvam_api_key, config.month_agent, charge_extra)
    return with_services(Services(config, db, provider, agent=agent, month=month))


app = build(load())
