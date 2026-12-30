import os
import tempfile
import unittest
from unittest import mock
from urllib.parse import parse_qs, urlsplit

from flask import Flask
from ronovo_portfolio_auth import portfolio_sso

from gunsystem import Catalog, Dice, HeldWeapon
from webapp import create_app

NO_PORTFOLIO = {"PORTFOLIO_SSO_URL": "", "PORTFOLIO_SSO_PUBLIC_KEY": ""}
KEY, PUBLIC_KEY = portfolio_sso.new_key_pair()
HIT, MISS = 1, 100


class LoadedDice(Dice):
    """Dice with fixed answers: by default every shot hits, does its base damage and is no critical. to_hit is
    one roll for every pellet, or a list handed out in order that fails when the code asks for one more."""

    def __init__(self, to_hit=HIT, damage_percent=100, critical=False, multiplier=3):
        self.hit_roll = to_hit
        self.percent = damage_percent
        self.critical = critical
        self.multiplier = multiplier
        self.crit_chance_asked = None

    def to_hit(self):
        return self.hit_roll if isinstance(self.hit_roll, int) else self.hit_roll.pop(0)

    def damage_percent(self):
        return self.percent

    def is_critical(self, crit_chance):
        self.crit_chance_asked = crit_chance
        return self.critical

    def critical_multiplier(self):
        return self.multiplier


def loaded(name: str) -> HeldWeapon:
    held = HeldWeapon(Catalog.get(name))
    held.reload()
    return held


def make_app(test: unittest.TestCase, portfolio: bool = False, dice: Dice | None = None, **settings) -> Flask:
    """An app with its own temporary data folder. Portfolio login is on only when asked for, whatever the shell
    running the tests has set. Shots are rolled with the given dice, or with loaded ones that always hit, and a
    balance report fires one magazine per range unless a setting says otherwise."""
    data_dir = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
    test.addCleanup(data_dir.cleanup)
    env = mock.patch.dict(os.environ, {"PORTFOLIO_SSO_URL": "http://portfolio.test",
                                       "PORTFOLIO_SSO_PUBLIC_KEY": PUBLIC_KEY} if portfolio else NO_PORTFOLIO)
    env.start()
    test.addCleanup(env.stop)
    return create_app({"TESTING": True, "SECRET_KEY": "test", "DATA_DIR": data_dir.name,
                       "DICE": dice or LoadedDice(), "BALANCE_MAGAZINES": 1, **settings})


def log_in(client, sub="1", aud="gunsystem"):
    query = parse_qs(urlsplit(client.get("/sso/login").location).query)
    assert query["app"] == ["gunsystem"]
    state = query["state"][0]
    return client.post("/sso/callback", data={"state": state,
                                              "token": portfolio_sso.issue(KEY, aud, sub, "ronovo", state)})
