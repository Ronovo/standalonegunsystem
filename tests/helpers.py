import os
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from flask import Flask
from ronovo_portfolio_auth import portfolio_sso

from gunsystem import combat
from webapp import create_app

NO_PORTFOLIO = {"PORTFOLIO_SSO_URL": "", "PORTFOLIO_SSO_PUBLIC_KEY": ""}

KEY, PUBLIC_KEY = portfolio_sso.new_key_pair()


def make_app(test: unittest.TestCase, portfolio: bool = False) -> Flask:
    """An app with its own temporary data folder. Portfolio login is on only when asked for, whatever the shell
    running the tests has set."""
    data_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    test.addCleanup(data_dir.cleanup)
    env = mock.patch.dict(os.environ, {"PORTFOLIO_SSO_URL": "http://portfolio.test",
                                       "PORTFOLIO_SSO_PUBLIC_KEY": PUBLIC_KEY} if portfolio else NO_PORTFOLIO)
    env.start()
    test.addCleanup(env.stop)
    return create_app({"TESTING": True, "SECRET_KEY": "test", "DATA_DIR": data_dir.name})


def rolls(hit: bool = True, critical: bool = False):
    """Fixes the combat rolls: every shot hits or misses, does its base damage, and is or isn't a critical."""
    def randint(low, high):
        if (low, high) == combat.DAMAGE_SPREAD:
            return 100
        if high == 100:
            return low if hit else high
        return low if critical else high

    return mock.patch.object(combat._RNG, "randint", side_effect=randint)


def log_in(client, sub="1", aud="gunsystem"):
    query = parse_qs(urlsplit(client.get("/sso/login").location).query)
    assert query["app"] == ["gunsystem"]
    state = query["state"][0]
    return client.post("/sso/callback", data={"state": state,
                                              "token": portfolio_sso.issue(KEY, aud, sub, "ronovo", state)})
