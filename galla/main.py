"""Wires the real parts together: uvicorn galla.main:app"""
from fastapi import FastAPI

from .api.app import with_services
from .api.session import Services, utc_now
from .config import Config, load
from .core.dates import shop_day
from .providers.base import Provider, ProviderDown
from .providers.mock import MockSarvam
from .providers.sarvam import Sarvam
from .store.db import Database


def build(config: Config) -> FastAPI:
    db = Database(config.database_url)
    db.migrate()

    def charge(paise: int) -> None:
        with db.accounts() as accounts:
            if not accounts.spend(shop_day(utc_now()), paise, config.daily_spend_limit_paise):
                raise ProviderDown("daily limit")

    provider: Provider = MockSarvam() if config.mock_sarvam else Sarvam(config.sarvam_api_key, charge)
    return with_services(Services(config, db, provider))


app = build(load())
