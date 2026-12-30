import unittest

from gunsystem import Catalog
from gunsystem.dummy import RANGES
from gunsystem.simulation import MagazineResult
from gunsystem.target import SIZES
from tests.helpers import LoadedDice, log_in, make_app
from webapp.balance import BalanceReports

NO_REPORT = b"No balance report has been run yet."


class BalanceReportTests(unittest.TestCase):
    """One report of 2 magazines per range, rolled with a to-hit of 60 every time: it lands up close and misses
    once distance or spray has added enough to it."""

    @classmethod
    def setUpClass(cls):
        reports = BalanceReports()
        reports.run("me", 2, LoadedDice(to_hit=60))
        cls.report = reports.latest("me")

    def test_the_report_says_what_it_fired_and_when(self):
        self.assertEqual(self.report.magazines, 2)
        self.assertRegex(self.report.finished, r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")
        self.assertGreaterEqual(self.report.seconds, 0)

    def test_the_table_has_a_row_per_weapon_and_fire_mode_for_one_size(self):
        rows = self.report.table("s")
        self.assertEqual(len(rows), sum(len(weapon.fire_modes) for weapon in Catalog.all()))
        self.assertEqual({cell.size for _, _, cells in rows for cell in cells}, {"s"})
        weapon, fire_mode, cells = rows[0]
        self.assertEqual((weapon.name, fire_mode.display_name), ("M1911", "Single Shot"))
        self.assertEqual([cell.distance for cell in cells], list(RANGES))

    def test_a_cell_holds_its_magazines_and_their_total(self):
        _, _, cells = self.report.table("s")[0]
        self.assertEqual([cell.total.hits for cell in cells], [14, 14, 14, 0, 0, 0, 0])
        self.assertEqual(cells[0].total, MagazineResult(hits=14, misses=0, destroyed=4, damage=700, crits=0))
        self.assertEqual([magazine.shots for magazine in cells[0].magazines], [7, 7])

    def test_unfiltered_results_are_every_cell(self):
        found = self.report.results()
        fire_modes = sum(len(weapon.fire_modes) for weapon in Catalog.all())
        self.assertEqual(len(found.cells), fire_modes * len(SIZES) * len(RANGES))
        self.assertEqual(found.cells, self.report.cells)
        self.assertEqual(found.summary.shots, sum(cell.total.shots for cell in found.cells))

    def test_filters_narrow_the_results_to_one_cell(self):
        found = self.report.results(weapon="M40A3", distance=500, size="s")
        [cell] = found.cells
        self.assertEqual((cell.weapon.name, cell.fire_mode.display_name, cell.size, cell.distance),
                         ("M40A3", "Single Shot", "s", 500))
        self.assertEqual(found.summary, cell.total)
        self.assertEqual(len(cell.magazines), 2)

    def test_best_and_worst_are_by_accuracy_among_the_cells_that_hit(self):
        found = self.report.results(weapon="M16A4", size="m")
        self.assertEqual(len(found.cells), 3 * len(RANGES))
        best, worst = found.best, found.worst
        self.assertEqual((best.fire_mode.display_name, best.distance, best.total.accuracy), ("Single Shot", 50, 100.0))
        self.assertEqual((worst.fire_mode.display_name, worst.distance, worst.total.accuracy),
                         ("Fully Automatic", 300, 11.67))
        self.assertEqual(found.no_hits, 6)

    def test_results_with_no_hits_at_all_have_no_best_or_worst(self):
        found = self.report.results(weapon="M1911", distance=500)
        self.assertEqual((found.best, found.worst, found.no_hits), (None, None, 3))
        self.assertEqual(self.report.results(weapon="Not A Gun").cells, [])


class KeepingTests(unittest.TestCase):
    def test_each_owner_keeps_their_latest_report(self):
        reports = BalanceReports()
        self.assertIsNone(reports.latest("1"))
        self.assertTrue(reports.run("1", 1, LoadedDice()))
        first = reports.latest("1")
        self.assertEqual(first.magazines, 1)
        self.assertEqual((reports.latest("2"), reports.latest(None)), (None, None))
        reports.run("1", 1, LoadedDice())
        self.assertIsNot(reports.latest("1"), first)

    def test_reports_are_dropped_for_the_owner_who_ran_one_longest_ago(self):
        reports = BalanceReports(keep=2)
        for owner in ("1", "2", "1", "3"):
            reports.run(owner, 1, LoadedDice())
        kept = {owner: reports.latest(owner) is not None for owner in ("1", "2", "3")}
        self.assertEqual(kept, {"1": True, "2": False, "3": True})

    def test_only_one_report_runs_at_a_time(self):
        reports = BalanceReports()
        second = []

        class Interrupting(LoadedDice):
            def to_hit(self):
                if not second:
                    second.append(reports.run("2", 1, LoadedDice()))
                return super().to_hit()

        self.assertTrue(reports.run("1", 1, Interrupting()))
        self.assertEqual(second, [False])
        self.assertIsNone(reports.latest("2"))
        self.assertTrue(reports.run("2", 1, LoadedDice()))


class BalanceAccessTests(unittest.TestCase):
    def setUp(self):
        self.app = make_app(self, portfolio=True)

    def logged_in(self, sub):
        client = self.app.test_client()
        log_in(client, sub)
        return client

    def test_running_needs_a_login(self):
        client = self.app.test_client()
        self.assertIn(b"Log in with your portfolio account to run", client.get("/balance").data)
        page = client.post("/balance", follow_redirects=True).data
        self.assertIn(b"Log in with your portfolio account to run a balance report.", page)
        self.assertIn(NO_REPORT, client.get("/balance/results").data)

    def test_each_account_sees_its_own_results(self):
        first, second = self.logged_in("1"), self.logged_in("2")
        first.post("/balance")
        self.assertNotIn(NO_REPORT, first.get("/balance/results").data)
        self.assertIn(NO_REPORT, second.get("/balance/results").data)


class BalanceBusyTests(unittest.TestCase):
    def test_a_second_run_is_turned_away_while_one_is_running(self):
        pages = []

        class Interrupting(LoadedDice):
            def to_hit(self):
                if not pages:
                    pages.append(app.test_client().post("/balance", follow_redirects=True).get_data(as_text=True))
                return super().to_hit()

        app = make_app(self, dice=Interrupting())
        page = app.test_client().post("/balance", follow_redirects=True).get_data(as_text=True)
        self.assertIn("Report finished.", page)
        self.assertIn("Another balance report is running. Try again in a few seconds.", pages[0])


if __name__ == "__main__":
    unittest.main()
