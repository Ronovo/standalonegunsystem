import os
import tempfile
import unittest

from webapp.players import Players
from webapp.progress import Progress

M1911 = {"weapon": "M1911"}
AK47 = {"weapon": "AK47"}


class Cookie(dict):
    """Stands in for the browser's session cookie."""

    permanent = False


class LoggedOutTests(unittest.TestCase):
    def setUp(self):
        self.now = 100
        self.cookie = Cookie()
        self.progress = Progress(self.cookie, clock=lambda: self.now)

    def test_a_new_browser_has_nothing(self):
        self.assertEqual((self.progress.range_state, self.progress.destroyed, self.progress.account,
                          self.progress.username), (None, 0, None, None))

    def test_the_range_and_count_are_kept_in_the_cookie_for_good(self):
        self.progress.save_range(M1911, destroyed=1)
        self.progress.save_range(AK47, destroyed=2)
        self.assertEqual((self.progress.range_state, self.progress.destroyed), (AK47, 3))
        self.assertTrue(self.cookie.permanent)

    def test_only_a_changed_range_is_stamped(self):
        self.progress.save_range(M1911)
        self.now = 200
        self.progress.save_range(dict(M1911))
        self.assertEqual(self.cookie["saved_at"], 100)
        self.progress.save_range(AK47)
        self.assertEqual(self.cookie["saved_at"], 200)

    def test_a_dummy_is_counted_even_if_the_range_comes_back_unchanged(self):
        self.progress.save_range(M1911)
        self.now = 200
        self.progress.save_range(dict(M1911), destroyed=1)
        self.assertEqual((self.progress.destroyed, self.cookie["saved_at"]), (1, 100))

    def test_nothing_is_written_when_nothing_changed(self):
        self.progress.save_range(None)
        self.assertEqual(self.cookie, {})
        self.assertFalse(self.cookie.permanent)

    def test_leaving_the_range_removes_it_and_counts_as_a_change(self):
        self.progress.save_range(M1911, destroyed=1)
        self.now = 200
        self.progress.save_range(None)
        self.assertEqual((self.progress.range_state, self.progress.destroyed, self.cookie["saved_at"]), (None, 1, 200))

    def test_an_account_in_the_cookie_is_ignored_without_an_account_store(self):
        self.cookie["portfolio_sub"] = "1"
        self.assertIsNone(self.progress.account)
        self.progress.save_range(M1911, destroyed=1)
        self.assertEqual((self.progress.range_state, self.progress.destroyed), (M1911, 1))


class AccountTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory(ignore_cleanup_errors=True)
        self.addCleanup(folder.cleanup)
        self.players = Players(os.path.join(folder.name, "players.db"))
        self.now = 100

    def browser(self, log_in=None):
        progress = Progress(Cookie(), self.players, clock=lambda: self.now)
        if log_in:
            progress.log_in(log_in, "user " + log_in)
        return progress

    def test_logging_in_names_the_account(self):
        progress = self.browser(log_in="1")
        self.assertEqual((progress.account, progress.username), ("1", "user 1"))
        self.assertTrue(progress.cookie.permanent)

    def test_progress_follows_the_account_to_another_browser(self):
        first = self.browser(log_in="1")
        first.save_range(M1911, destroyed=2)
        second = self.browser(log_in="1")
        self.assertEqual((second.range_state, second.destroyed), (M1911, 2))

    def test_progress_made_in_one_clock_tick_still_reaches_the_account(self):
        first = self.browser(log_in="1")
        first.save_range(M1911)
        first.save_range(AK47, destroyed=1)
        second = self.browser(log_in="1")
        self.assertEqual((second.range_state, second.destroyed), (AK47, 1))

    def test_every_dummy_is_added_to_the_account_whichever_browser_destroyed_it(self):
        laptop, phone = self.browser(log_in="1"), self.browser(log_in="1")
        laptop.save_range(M1911, destroyed=3)
        self.assertEqual(laptop.destroyed, 3)
        phone.save_range(AK47, destroyed=2)
        self.assertEqual(phone.destroyed, 5)
        laptop.save_range(AK47, destroyed=1)
        self.assertEqual(laptop.destroyed, 6)
        self.assertEqual(self.browser(log_in="1").destroyed, 6)

    def test_dummies_destroyed_while_logged_out_are_added_at_login_once(self):
        self.browser(log_in="1").save_range(M1911, destroyed=3)
        guest = self.browser()
        guest.save_range(AK47, destroyed=2)
        guest.log_in("1", "user 1")
        self.assertEqual(guest.destroyed, 5)
        guest.log_in("1", "user 1")
        self.assertEqual(guest.destroyed, 5)
        self.assertEqual(self.browser(log_in="1").destroyed, 5)

    def test_the_newer_range_wins_at_login(self):
        self.browser(log_in="1").save_range(M1911)
        self.now = 200
        newer = self.browser()
        newer.save_range(AK47)
        newer.log_in("1", "user 1")
        self.assertEqual(newer.range_state, AK47)
        self.assertEqual(self.browser(log_in="1").range_state, AK47)

    def test_an_older_range_on_the_browser_gives_way_to_the_account(self):
        older = self.browser()
        older.save_range(M1911)
        self.now = 200
        self.browser(log_in="1").save_range(AK47)
        older.log_in("1", "user 1")
        self.assertEqual((older.range_state, older.cookie["saved_at"]), (AK47, 200))

    def test_leaving_the_range_on_another_browser_clears_an_older_range(self):
        older = self.browser()
        older.save_range(M1911)
        self.now = 200
        newer = self.browser(log_in="1")
        newer.save_range(AK47)
        self.now = 300
        newer.save_range(None)
        older.log_in("1", "user 1")
        self.assertIsNone(older.range_state)

    def test_an_action_that_changed_nothing_does_not_count_as_newer(self):
        old = self.browser(log_in="1")
        old.save_range(M1911)
        self.now = 200
        self.browser(log_in="1").save_range(AK47)
        self.now = 300
        old.save_range(dict(M1911))
        old.log_in("1", "user 1")
        self.assertEqual(old.range_state, AK47)

    def test_logging_out_clears_the_browser_and_the_account_keeps_it(self):
        progress = self.browser(log_in="1")
        progress.save_range(M1911, destroyed=2)
        progress.log_out()
        self.assertEqual(progress.cookie, {})
        progress.log_in("1", "user 1")
        self.assertEqual((progress.range_state, progress.destroyed), (M1911, 2))

    def test_the_last_accounts_count_does_not_join_the_next_account(self):
        progress = self.browser(log_in="1")
        progress.save_range(M1911, destroyed=1)
        progress.log_out()
        progress.save_range(AK47)
        progress.log_in("2", "user 2")
        self.assertEqual((progress.range_state, progress.destroyed), (AK47, 0))
        self.assertEqual(self.browser(log_in="1").destroyed, 1)

    def test_play_while_logged_out_joins_the_account_that_logs_in_next(self):
        progress = self.browser(log_in="1")
        progress.log_out()
        progress.save_range(AK47, destroyed=2)
        progress.log_in("2", "user 2")
        self.assertEqual((progress.range_state, progress.destroyed), (AK47, 2))
        second = self.browser(log_in="2")
        self.assertEqual((second.range_state, second.destroyed), (AK47, 2))
        first = self.browser(log_in="1")
        self.assertEqual((first.range_state, first.destroyed), (None, 0))

    def test_switching_accounts_without_logging_out_starts_from_the_new_accounts_copy(self):
        progress = self.browser(log_in="1")
        progress.save_range(M1911, destroyed=4)
        progress.log_in("2", "user 2")
        self.assertEqual((progress.account, progress.range_state, progress.destroyed), ("2", None, 0))
        first = self.browser(log_in="1")
        self.assertEqual((first.range_state, first.destroyed), (M1911, 4))


class PlayersTests(unittest.TestCase):
    def test_a_merge_adds_to_the_count_and_keeps_the_newer_range(self):
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as folder:
            players = Players(os.path.join(folder, "players.db"))
            self.assertEqual(players.merge("1", AK47, saved_at=200, destroyed=5), (AK47, 5, 200))
            self.assertEqual(players.merge("1", M1911, saved_at=100, destroyed=1), (AK47, 6, 200))
            self.assertEqual(players.merge("1", None, saved_at=200), (None, 6, 200))
            self.assertEqual(players.merge("2", None, saved_at=0), (None, 0, 0))


if __name__ == "__main__":
    unittest.main()
