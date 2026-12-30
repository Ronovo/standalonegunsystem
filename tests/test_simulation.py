import unittest

from gunsystem import Catalog, FireMode, HeldWeapon
from gunsystem.dummy import Dummy
from gunsystem.simulation import MagazineResult, combine, pull_trigger, rounds_for_pull, run_magazines
from tests.helpers import HIT, MISS, LoadedDice, loaded


def marks(shots):
    return "".join("+" if result.hit else "-" for result, _ in shots)


class DummyInstanceTests(unittest.TestCase):
    def test_dummies_do_not_share_health(self):
        small = Dummy(50, "s")
        other = Dummy(50, "s")
        small.take_damage(125)
        self.assertTrue(small.is_destroyed())
        self.assertEqual(other.health, 125)

    def test_dummies_are_told_apart_by_their_health(self):
        hurt, fresh = Dummy(50, "s"), Dummy(50, "s")
        self.assertEqual(hurt, fresh)
        hurt.take_damage(100)
        self.assertNotEqual(hurt, fresh)
        self.assertIn("health=25", repr(hurt))

    def test_reset_uses_size_health(self):
        large = Dummy(50, "l")
        large.take_damage(50)
        large.reset_health()
        self.assertEqual(large.health, 275)

    def test_a_dummy_takes_only_a_size_code(self):
        self.assertEqual(Dummy(50, "l").size_label, "Large")
        with self.assertRaises(ValueError):
            Dummy(50, "Large")


class TriggerPullTests(unittest.TestCase):
    def test_rounds_follow_the_fire_mode(self):
        rifle = Catalog.get("M16A4")
        self.assertEqual(rounds_for_pull(rifle, FireMode.SINGLE, 12), 1)
        self.assertEqual(rounds_for_pull(rifle, FireMode.BURST, 12), 3)
        self.assertEqual([rounds_for_pull(rifle, FireMode.AUTO, asked) for asked in (12, 1, 999)], [12, 2, 30])

    def test_full_auto_with_nothing_asked_for_fires_one_second(self):
        fired = {name: rounds_for_pull(Catalog.get(name), FireMode.AUTO) for name in ("MP5", "USAS-12", "Glock 18")}
        self.assertEqual(fired, {"MP5": 13, "USAS-12": 5, "Glock 18": 18})

    def test_a_pull_fires_what_is_left_when_the_weapon_holds_less(self):
        held = HeldWeapon(Catalog.get("M16A4"), ammo=2)
        out_of_range = Dummy(500, "l")
        self.assertEqual(marks(pull_trigger(held, out_of_range, FireMode.BURST, dice=LoadedDice(to_hit=[]))), "--")
        self.assertEqual(held.ammo, 0)
        self.assertEqual(pull_trigger(held, out_of_range, FireMode.BURST), [])

    def test_a_pull_stops_when_the_dummy_is_destroyed(self):
        held = loaded("AK47")
        dummy = Dummy(50, "s")
        shots = pull_trigger(held, dummy, FireMode.AUTO, 13, LoadedDice())
        self.assertEqual(marks(shots), "++")
        self.assertEqual([health for _, health in shots], [25, 0])
        self.assertTrue(dummy.is_destroyed())
        self.assertEqual(held.ammo, 28)

    def test_spray_widens_along_one_pull_and_starts_over_on_the_next(self):
        held = loaded("MP5")
        dice, far = LoadedDice(to_hit=30, damage_percent=0), Dummy(300, "l")
        self.assertEqual(marks(pull_trigger(held, far, FireMode.AUTO, 13, dice)), "++++++++++---")
        self.assertEqual(marks(pull_trigger(held, far, FireMode.AUTO, 13, dice)), "++++++++++---")


class MagazineRunTests(unittest.TestCase):
    def test_a_magazine_counts_hits_misses_damage_and_dummies(self):
        dice = LoadedDice(to_hit=[HIT, HIT, MISS, HIT, HIT, MISS, HIT])
        [magazine] = run_magazines(Catalog.get("M1911"), 1, Dummy(100, "s"), FireMode.SINGLE, dice)
        self.assertEqual((magazine.hits, magazine.misses, magazine.crits), (5, 2, 0))
        self.assertEqual((magazine.damage, magazine.destroyed), (250, 1))
        self.assertEqual((magazine.shots, magazine.accuracy), (7, 71.43))

    def test_criticals_are_counted(self):
        dice = LoadedDice(critical=True, multiplier=3)
        [magazine] = run_magazines(Catalog.get("M1911"), 1, Dummy(100, "s"), FireMode.SINGLE, dice)
        self.assertEqual((magazine.hits, magazine.crits, magazine.damage, magazine.destroyed), (7, 7, 1050, 7))

    def test_the_weapon_is_loaded_before_every_magazine(self):
        magazines = run_magazines(Catalog.get("MP5"), 3, Dummy(100, "m"), FireMode.SINGLE, LoadedDice(to_hit=MISS))
        self.assertEqual([m.shots for m in magazines], [30, 30, 30])

    def test_full_auto_starts_a_new_string_on_every_pull(self):
        dice = LoadedDice(to_hit=30, damage_percent=0)
        magazines = run_magazines(Catalog.get("MP5"), 2, Dummy(300, "l"), FireMode.AUTO, dice)
        self.assertEqual([(m.hits, m.misses) for m in magazines], [(24, 6), (24, 6)])

    def test_the_dummy_starts_each_run_at_full_health(self):
        dummy = Dummy(100, "s")
        dummy.take_damage(100)
        [magazine] = run_magazines(Catalog.get("M1911"), 1, dummy, FireMode.SINGLE, LoadedDice())
        self.assertEqual(magazine.destroyed, 2)

    def test_magazines_add_up(self):
        total = combine([MagazineResult(hits=3, misses=1, destroyed=1, damage=150, crits=1),
                         MagazineResult(hits=1, misses=3, damage=50)])
        self.assertEqual(total, MagazineResult(hits=4, misses=4, destroyed=1, damage=200, crits=1))
        self.assertEqual((total.shots, total.accuracy), (8, 50.0))
        self.assertEqual(combine([]).accuracy, 0.0)


if __name__ == "__main__":
    unittest.main()
