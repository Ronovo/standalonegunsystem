import os

from flask import Flask, flash, redirect, url_for

from ronovo_portfolio_auth import portfolio_sso, web_session

from gunsystem import Dice
from webapp import progress
from webapp.balance import MAGAZINES_PER_RANGE, BalanceReports
from webapp.players import Players
from webapp.views import bp


def create_app(config: dict | None = None) -> Flask:
    app = Flask(__name__)
    app.config["DATA_DIR"] = os.environ.get("DATA_DIR", "data")
    app.config["DICE"] = Dice()
    app.config["BALANCE_MAGAZINES"] = MAGAZINES_PER_RANGE
    if config:
        app.config.update(config)
    app.config["PORTFOLIO_LOGIN"] = portfolio_sso.enabled()
    app.extensions["balance_reports"] = BalanceReports()
    web_session.configure(app, "gunsystem", app.config["DATA_DIR"])
    app.register_blueprint(bp)
    if app.config["PORTFOLIO_LOGIN"]:
        add_portfolio_login(app)
    return app


def add_portfolio_login(app: Flask) -> None:
    """Adds the portfolio login and logout routes, and the database the accounts' progress is kept in."""
    os.makedirs(app.config["DATA_DIR"], exist_ok=True)
    app.extensions["players"] = Players(os.path.join(app.config["DATA_DIR"], "players.db"))

    def portfolio_login(account):
        progress.current().log_in(account["sub"], account["username"])
        return redirect(url_for("main.menu"))

    def portfolio_error(reason):
        flash(portfolio_sso.LOGIN_MESSAGES[reason])
        return redirect(url_for("main.menu"))

    portfolio_sso.add_flask_routes(app, "gunsystem", portfolio_login, portfolio_error)

    @app.post("/logout")
    def logout():
        progress.current().log_out()
        return redirect(url_for("main.menu"))

    @app.context_processor
    def inject_portfolio():
        return {"portfolio_url": portfolio_sso.portfolio_url(), "portfolio_user": progress.current().username}
