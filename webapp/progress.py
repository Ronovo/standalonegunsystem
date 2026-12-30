import time

from flask import current_app, session

from webapp.players import Players


class Progress:
    """One browser's range and destroyed count, and the portfolio account logged in on it.

    Both are kept in the browser's cookie. While an account is logged in they are kept for the account too, so
    they follow it to other browsers. Play while logged out belongs to nobody and joins the account that logs in
    next. Logging out, or logging in as a different account, clears them from the browser: the account's copy
    already has them."""

    def __init__(self, cookie, players: Players | None = None, clock=time.time):
        self.cookie = cookie
        self.players = players
        self.clock = clock

    @property
    def account(self) -> str | None:
        """The account logged in on this browser. Without an account store there is none, whatever the cookie says."""
        return self.cookie.get("portfolio_sub") if self.players else None

    @property
    def username(self) -> str | None:
        return self.cookie.get("portfolio_user")

    @property
    def range_state(self) -> dict | None:
        return self.cookie.get("range")

    @property
    def destroyed(self) -> int:
        return self.cookie.get("destroyed", 0)

    def save_range(self, state: dict | None, destroyed: int = 0) -> None:
        """Keep the range as it now stands, None once the player has left it, and count the dummies just
        destroyed. Only a range that changed is stamped as newer, and nothing is written when nothing changed."""
        saved_at = self.cookie.get("saved_at", 0)
        if state != self.range_state:
            saved_at = self.clock()
        elif not destroyed:
            return
        self._keep(state, saved_at, destroyed)

    def log_in(self, sub: str, username: str) -> None:
        owner = self.account
        if owner not in (None, sub):
            self._forget()
        logged_out_count = 0 if owner == sub else self.destroyed
        self.cookie["portfolio_sub"] = sub
        self.cookie["portfolio_user"] = username
        self._keep(self.range_state, self.cookie.get("saved_at", 0), logged_out_count)

    def log_out(self) -> None:
        self._forget()
        self.cookie.pop("portfolio_sub", None)
        self.cookie.pop("portfolio_user", None)

    def _keep(self, state: dict | None, saved_at: float, new_destroyed: int) -> None:
        """Writes the range and count to the cookie. With an account logged in they go through its copy first,
        which adds to its count and may hand back a newer range."""
        if self.account:
            state, destroyed, saved_at = self.players.merge(self.account, state, saved_at, new_destroyed)
        else:
            destroyed = self.destroyed + new_destroyed
        self.cookie.permanent = True
        if state:
            self.cookie["range"] = state
        else:
            self.cookie.pop("range", None)
        self.cookie["destroyed"] = destroyed
        self.cookie["saved_at"] = saved_at

    def _forget(self) -> None:
        for key in ("range", "destroyed", "saved_at"):
            self.cookie.pop(key, None)


def current() -> Progress:
    """The progress of the browser making this request."""
    return Progress(session, current_app.extensions.get("players"))
