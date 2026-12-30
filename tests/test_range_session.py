import unittest

from gunsystem import Catalog
from tests.helpers import MISS, LoadedDice
from webapp.range_session import LOG_LENGTH, RangeSession


def enter(weapon="M1911", size="s", distance=50):
    return RangeSession.enter(Catalog.get(weapon), size, distance)


def missing():
    return LoadedDice(to_hit=MISS)


class EnteringTests(unittest.TestCase):
    def test_a_new_range_has_a_loaded_weapon_and_a_fresh_dummy(self):
        self.assertEqual(enter("MP5", "m", 100).to_state(), {
            "weapon": "MP5", "ammo": 30, "mode": "s", "reloading": False, "size": "m", "distance": 100,
            "health": 200, "log": [], "pulls": 0, "rounds": 13,
        })

    def test_full_auto_starts_at_one_second_of_fire_or_a_magazine_if_that_is_less(self):
        self.assertEqual([enter(name).to_state()["rounds"] for name in ("USAS-12", "Glock 18")], [5, 18])

    def test_switching_weapons_keeps_the_dummy_and_the_log(self):
        session = enter("MP5", "l", 300)
        session.set_fire_mode("fa")
        session.fire(5, LoadedDice())
        self.assertEqual(session.equip(Catalog.get("USAS-12")), "Switched to the USAS-12.")
        view = session.view()
        self.assertEqual((view["weapon"].name, view["ammo"], view["fire_mode"].value), ("USAS-12", 10, "s"))
        self.assertEqual((view["dummy"]["size"], view["dummy"]["distance"], view["dummy"]["health"]), ("l", 300, 150))
        self.assertEqual((view["pulls"], len(view["log"])), (1, 1))
        self.assertEqual(session.to_state()["rounds"], 5)


class FiringTests(unittest.TestCase):
    def test_a_pull_spends_ammo_and_is_logged_shot_by_shot(self):
        session = enter("M1911", "s", 50)
        self.assertIsNone(session.fire(1, LoadedDice()))
        view = session.view()
        self.assertEqual((view["ammo"], view["pulls"], view["dummy"]["health"]), (6, 1, 75))
        self.assertEqual(view["log"], [{"mode": "Single Shot", "distance": 50, "marks": "+", "hits": 1, "damage": 50,
                                        "pellets": 1, "shots": [[50, 75, 1]]}])

    def test_marks_tell_hits_criticals_and_misses_apart_newest_pull_first(self):
        session = enter("M1911", "l", 50)
        for dice in (LoadedDice(), LoadedDice(critical=True), missing()):
            session.fire(1, dice)
        self.assertEqual([entry["marks"] for entry in session.view()["log"]], ["-", "*", "+"])

    def test_a_burst_fires_three_and_full_auto_the_rounds_asked_for(self):
        session = enter("AK47", "l", 450)
        session.set_fire_mode("3r")
        session.fire(12, missing())
        session.set_fire_mode("fa")
        self.assertEqual(session.view()["rounds"], 10)
        session.fire(12, missing())
        self.assertEqual([len(entry["marks"]) for entry in session.view()["log"]], [12, 3])
        self.assertEqual(session.view()["ammo"], 15)

    def test_full_auto_remembers_the_rounds_asked_for_between_two_and_a_magazine(self):
        session = enter("FN FAL", "l", 500)
        session.set_fire_mode("fa")
        shown = [session.view()["rounds"]]
        for asked in (5, 1, 999999):
            session.fire(asked, missing())
            session.reload()
            shown.append(session.view()["rounds"])
        self.assertEqual(shown, [11, 5, 2, 20])

    def test_the_rounds_and_label_shown_follow_the_fire_mode(self):
        session = enter("M16A4")
        shown = {}
        for mode in ("s", "3r", "fa"):
            session.set_fire_mode(mode)
            shown[mode] = (session.view()["rounds"], session.view()["fire_label"])
        self.assertEqual(shown, {"s": (1, "a shot"), "3r": (3, "a 3 round burst"), "fa": (13, "a string")})

    def test_an_empty_weapon_does_not_fire(self):
        session = enter(".38 Special")
        for _ in range(6):
            session.fire(1, missing())
        before = session.to_state()
        self.assertEqual(session.fire(1, LoadedDice(to_hit=[])), "Out of Ammo! Try Reloading.")
        self.assertEqual(session.to_state(), before)

    def test_a_destroyed_dummy_is_counted_once_and_takes_no_more_shots(self):
        session = enter("Barrett .50Cal", "s", 500)
        session.fire(1, LoadedDice())
        dummy = session.view()["dummy"]
        self.assertEqual((session.dummies_destroyed, dummy["destroyed"], dummy["health"]), (1, True, 0))
        before = session.to_state()
        self.assertEqual(session.fire(1, LoadedDice(to_hit=[])), "The dummy is already destroyed. Set up a new one.")
        self.assertEqual((session.to_state(), session.dummies_destroyed), (before, 1))

    def test_the_shot_log_keeps_six_pulls_and_only_the_newest_shot_by_shot(self):
        session = enter("MP5", "l", 300)
        for _ in range(LOG_LENGTH + 2):
            session.fire(1, missing())
        view = session.view()
        self.assertEqual(["shots" in entry for entry in view["log"]], [True] + [False] * (LOG_LENGTH - 1))
        self.assertEqual(view["pulls"], LOG_LENGTH + 2)

    def test_live_state_is_what_the_page_needs_to_play_a_pull(self):
        session = enter("M1911", "s", 50)
        self.assertEqual(session.live_state(), {
            "weapon": {"ammo": 7, "max_ammo": 7},
            "dummy": {"health": 125, "max_health": 125, "destroyed": False},
            "pulls": 0,
            "last_pull": None,
        })
        session.fire(1, LoadedDice())
        state = session.live_state()
        self.assertEqual((state["weapon"]["ammo"], state["pulls"], state["last_pull"]["shots"]), (6, 1, [[50, 75, 1]]))


class FireModeTests(unittest.TestCase):
    def test_next_cycles_through_the_weapon_modes(self):
        session = enter("AK47")
        self.assertEqual([session.set_fire_mode("next") for _ in range(3)], [
            "Fire mode is now 3 Round Burst", "Fire mode is now Fully Automatic", "Fire mode is now Single Shot"])

    def test_a_mode_the_weapon_lacks_or_nobody_has_is_refused(self):
        session = enter("M1911")
        for value in ("fa", "laser", ""):
            self.assertEqual(session.set_fire_mode(value), "That fire mode is not available on this weapon.")
        self.assertEqual(session.to_state()["mode"], "s")


class DummyTests(unittest.TestCase):
    def test_moving_the_dummy_changes_the_hit_chance(self):
        session = enter("M1911", "m", 100)
        self.assertEqual(session.view()["hit_percent"], 80)
        self.assertEqual(session.move_dummy(300), "Dummy has been set to range of 300")
        self.assertEqual((session.view()["dummy"]["distance"], session.view()["hit_percent"]), (300, 0))

    def test_a_standing_dummy_is_not_replaced(self):
        session = enter(size="s")
        self.assertEqual(session.new_dummy("l"), "Finish off the current dummy first.")
        self.assertEqual(session.view()["dummy"]["size"], "s")

    def test_a_destroyed_dummy_is_replaced_at_the_same_distance(self):
        session = enter("Barrett .50Cal", "s", 500)
        session.fire(1, LoadedDice())
        self.assertEqual(session.new_dummy("l"), "New large dummy set up at 500 m.")
        dummy = session.view()["dummy"]
        self.assertEqual((dummy["size_label"], dummy["distance"], dummy["health"], dummy["destroyed"]),
                         ("Large", 500, 275, False))

    def test_the_dummy_is_drawn_smaller_the_farther_it_stands(self):
        drawn = {distance: enter(size="m", distance=distance).view()["dummy"] for distance in (50, 500)}
        self.assertEqual((drawn[50]["far"], drawn[50]["height"]), (0, 150))
        self.assertEqual((drawn[500]["far"], drawn[500]["height"]), (1, 68))


class ReloadTests(unittest.TestCase):
    def test_a_magazine_goes_in_at_once(self):
        session = enter("M1911")
        session.fire(1, missing())
        self.assertEqual(session.view()["reload_label"], "Reload magazine")
        self.assertEqual(session.reload(), "Weapon is reloaded!")
        self.assertEqual((session.view()["ammo"], session.view()["reload_label"]), (7, None))

    def test_a_full_weapon_is_not_reloaded(self):
        self.assertEqual(enter().reload(), "Ammo already full. No need to reload.")

    def test_a_shotgun_loads_one_shell_at_a_time(self):
        session = enter("W1200")
        for _ in range(2):
            session.fire(1, missing())
        self.assertEqual(session.view()["reload_label"], "Load shell")
        self.assertEqual([session.reload(), session.reload()],
                         ["One shell loaded. 1 remaining.", "One shell loaded. 0 remaining."])
        self.assertEqual(session.view()["ammo"], 7)

    def test_a_revolver_is_emptied_then_loaded_round_by_round_across_saves(self):
        session = enter(".38 Special")
        session.fire(1, missing())
        self.assertEqual(session.view()["reload_label"], "Empty cylinder")
        self.assertEqual(session.reload(), "Gun unloaded. Load rounds one at a time.")
        self.assertEqual((session.view()["ammo"], session.view()["reload_label"]), (0, "Load round"))
        self.assertEqual(session.reload(), "One bullet loaded. 5 remaining.")
        session = RangeSession.from_state(session.to_state())
        self.assertEqual(session.view()["reload_label"], "Load round")
        for _ in range(5):
            session.reload()
        self.assertEqual((session.view()["ammo"], session.to_state()["reloading"]), (6, False))


class SavedStateTests(unittest.TestCase):
    def played(self):
        session = enter("FN FAL", "s", 50)
        session.set_fire_mode("fa")
        session.fire(3, missing())
        return session

    def test_a_range_comes_back_as_it_was_saved(self):
        state = self.played().to_state()
        restored = RangeSession.from_state(state)
        self.assertEqual(restored.to_state(), state)
        self.assertEqual(restored.view(), self.played().view())
        self.assertEqual(restored.dummies_destroyed, 0)

    def test_a_missing_key_starts_over(self):
        state = self.played().to_state()
        self.assertEqual(len(state), 10)
        for key in state:
            with self.subTest(key=key):
                self.assertIsNone(RangeSession.from_state({k: v for k, v in state.items() if k != key}))

    def test_a_value_that_could_not_have_been_saved_starts_over(self):
        bad = {
            "weapon": ["Not A Gun", None, ["FN FAL"]],
            "ammo": [-1, 21, "20", True],
            "mode": ["nonsense", None],
            "reloading": ["yes", 1, None],
            "size": ["x", None, ["s"]],
            "distance": [75, "50", None],
            "health": [-1, 126, "125"],
            "log": ["nonsense", None, [{"mode": "Single Shot"}], ["+"]],
            "pulls": [-1, "0", None],
            "rounds": [-1, 21, "2"],
        }
        state = self.played().to_state()
        self.assertEqual(set(bad), set(state))
        for key, values in bad.items():
            for value in values:
                with self.subTest(key=key, value=value):
                    self.assertIsNone(RangeSession.from_state({**state, key: value}))

    def test_a_fire_mode_the_weapon_lacks_starts_over(self):
        self.assertIsNone(RangeSession.from_state({**enter("M1911").to_state(), "mode": "fa"}))

    def test_something_that_is_not_a_saved_range_starts_over(self):
        for state in ("nonsense", [], 7):
            with self.subTest(state=state):
                self.assertIsNone(RangeSession.from_state(state))


if __name__ == "__main__":
    unittest.main()
