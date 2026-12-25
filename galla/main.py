"""Wires the real parts together: uvicorn galla.main:app"""
from fastapi import FastAPI

from .api.app import with_services
from .api.session import Services, utc_now
from .config import Config, load
from .core.dates import shop_day
from .providers.agent import VoiceAgent
from .providers.base import Provider, ProviderDown
from .providers.mock import MockSarvam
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

    def charge_call(paise: int) -> None:
        """Live calls stop at three quarters of the day's money, so cards and bills can still be read."""
        charge(paise, config.daily_spend_limit_paise * 3 // 4)

    provider: Provider = MockSarvam() if config.mock_sarvam else Sarvam(config.sarvam_api_key, charge)
    live = config.live_calls
    agent = VoiceAgent(live.api_key, live.org, live.workspace, live.agent, live.version, charge_call) if live else None
    return with_services(Services(config, db, provider, agent=agent))


app = build(load())
