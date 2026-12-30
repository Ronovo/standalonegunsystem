import re
import unittest

from tests.helpers import log_in, make_app


class PortfolioOffTests(unittest.TestCase):
    def test_no_portfolio_login_without_config(self):
        client = make_app(self).test_client()
        self.assertNotIn(b"Log in with portfolio account", client.get("/").data)
        self.assertEqual(client.get("/sso/login").status_code, 404)


class PortfolioLoginTests(unittest.TestCase):
    def setUp(self):
        self.app = make_app(self, portfolio=True)

    def enter_range(self, client, weapon):
        client.post("/range/setup", data={"weapon": weapon, "size": "s", "distance": "50"})

    def range_weapon(self, client):
        """The weapon on the browser's range, or None when it has no range."""
        match = re.search(r'<strong class="display">([^<]+)</strong>', client.get("/range").get_data(as_text=True))
        return match.group(1) if match else None

    def destroyed(self, client):
        page = client.get("/").get_data(as_text=True)
        return int(re.search(r"Dummies destroyed</span><strong>(\d+)</strong>", page).group(1))

    def test_login_shows_the_account_and_logout_clears_the_browser(self):
        client = self.app.test_client()
        page = client.get("/").data
        self.assertIn(b"Log in with portfolio account", page)
        self.assertIn(b'data-portfolio-url="http://portfolio.test"', page)
        self.assertEqual(log_in(client).status_code, 302)
        self.assertIn(b"ronovo: Log out", client.get("/").data)
        self.enter_range(client, "M1911")
        client.post("/logout")
        self.assertIn(b"Log in with portfolio account", client.get("/").data)
        self.assertIsNone(self.range_weapon(client))
        log_in(client)
        self.assertEqual(self.range_weapon(client), "M1911")

    def test_progress_follows_the_account_to_another_browser(self):
        first = self.app.test_client()
        log_in(first)
        self.enter_range(first, "M1911")
        for _ in range(3):
            first.post("/range/fire")
        self.assertEqual(self.destroyed(first), 1)

        second = self.app.test_client()
        self.assertEqual(self.destroyed(second), 0)
        log_in(second)
        self.assertEqual((self.range_weapon(second), self.destroyed(second)), ("M1911", 1))

    def test_a_second_account_on_the_same_browser_starts_without_the_first_ones_range(self):
        client = self.app.test_client()
        log_in(client, "1")
        self.enter_range(client, "M1911")
        client.post("/logout")
        log_in(client, "2")
        self.assertIsNone(self.range_weapon(client))
        log_in(client, "1")
        self.assertEqual(self.range_weapon(client), "M1911")
        log_in(client, "2")
        self.assertIsNone(self.range_weapon(client))

    def test_range_played_after_logging_out_joins_the_next_account(self):
        client = self.app.test_client()
        log_in(client, "1")
        client.post("/logout")
        self.enter_range(client, "AK47")
        log_in(client, "2")
        self.assertEqual(self.range_weapon(client), "AK47")

    def test_leaving_the_range_on_another_browser_clears_an_older_range(self):
        old = self.app.test_client()
        self.enter_range(old, "M1911")
        with old.session_transaction() as session:
            session["saved_at"] = 1
        newer = self.app.test_client()
        log_in(newer)
        self.enter_range(newer, "AK47")
        newer.post("/range/leave")
        log_in(old)
        self.assertIsNone(self.range_weapon(old))

    def test_bad_token_is_refused_with_a_message(self):
        client = self.app.test_client()
        response = log_in(client, aud="casino")
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/")
        page = client.get("/").data
        self.assertIn(b"That portfolio login didn&#39;t check out. Try again.", page)
        self.assertIn(b"Log in with portfolio account", page)

    def test_callback_without_a_login_in_progress_is_refused_with_a_message(self):
        client = self.app.test_client()
        response = client.post("/sso/callback", data={"state": "nope", "token": "any"})
        self.assertEqual(response.status_code, 302)
        self.assertEqual(response.location, "/")
        page = client.get("/").data
        self.assertIn(b"Your portfolio login expired. Try again.", page)
        self.assertIn(b"Log in with portfolio account", page)

    def test_session_cookie_is_same_site_lax(self):
        response = log_in(self.app.test_client())
        cookie = next(c for c in response.headers.getlist("Set-Cookie") if c.startswith("gunsystem_session="))
        self.assertIn("SameSite=Lax", cookie)


if __name__ == "__main__":
    unittest.main()
