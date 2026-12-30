import unittest
from dataclasses import FrozenInstanceError

from gunsystem import Catalog, HeldWeapon, ReloadStep
from tests.helpers import loaded


class CatalogTests(unittest.TestCase):
    def test_the_catalog_hands_out_one_weapon_that_cannot_be_changed(self):
        weapon = Catalog.get("M1911")
        self.assertIs(Catalog.get("M1911"), weapon)
        with self.assertRaises(FrozenInstanceError):
            weapon.damage = 500

    def test_held_weapons_start_unloaded_and_do_not_share_ammo(self):
        first, second = HeldWeapon(Catalog.get("M1911")), HeldWeapon(Catalog.get("M1911"))
        self.assertFalse(first.fire_shot())
        first.reload()
        first.fire_shot()
        self.assertEqual((first.ammo, second.ammo), (6, 0))

    def test_catalog_includes_all_weapons(self):
        names = [weapon.name for weapon in Catalog.all()]
        self.assertEqual(len(names), 26)
        self.assertIn("Spas-12", names)

    def test_unknown_weapon_raises(self):
        with self.assertRaises(KeyError):
            Catalog.get("Not A Gun")

    def test_rounds_per_pull_follow_the_rate_of_fire(self):
        pulls = {name: Catalog.get(name).rounds_per_pull for name in ("MP5", "USAS-12", "Glock 18", "W1200")}
        self.assertEqual(pulls, {"MP5": 13, "USAS-12": 5, "Glock 18": 20, "W1200": 1})

    def test_reload_labels_name_the_style(self):
        self.assertEqual(Catalog.get("M1911").reload_label, "2 s")
        self.assertEqual(Catalog.get("M1911").full_reload_seconds, 2.0)
        self.assertEqual(Catalog.get("W1200").full_reload_seconds, 4.2)
        self.assertEqual(Catalog.get("W1200").reload_label, "0.6 s per shell (4.2 s from empty)")
        self.assertEqual(Catalog.get(".38 Special").reload_label, "0.8 s per round (4.8 s from empty)")


class ReloadStepTests(unittest.TestCase):
    def test_magazine_reloads_in_one_step(self):
        held = HeldWeapon(Catalog.get("M1911"), ammo=1)
        self.assertIs(held.next_reload_step(), ReloadStep.MAGAZINE)
        held.take_reload_step(ReloadStep.MAGAZINE)
        self.assertEqual(held.ammo, 7)
        self.assertIsNone(held.next_reload_step())

    def test_a_full_weapon_takes_no_more_rounds(self):
        held = loaded("W1200")
        self.assertFalse(held.load_round())
        self.assertEqual(held.ammo, held.weapon.max_ammo)

    def test_revolver_empties_then_loads_one_round_at_a_time(self):
        held = HeldWeapon(Catalog.get(".38 Special"), ammo=2)
        self.assertIs(held.next_reload_step(), ReloadStep.EMPTY)
        held.take_reload_step(ReloadStep.EMPTY)
        self.assertEqual(held.ammo, 0)
        for rounds in (1, 2):
            self.assertIs(held.next_reload_step(), ReloadStep.ROUND)
            held.take_reload_step(ReloadStep.ROUND)
            self.assertEqual(held.ammo, rounds)

    def test_firing_part_way_through_loading_a_revolver_means_emptying_it_again(self):
        held = HeldWeapon(Catalog.get(".38 Special"), ammo=2, loading=True)
        self.assertIs(held.next_reload_step(), ReloadStep.ROUND)
        held.fire_shot()
        self.assertIs(held.next_reload_step(), ReloadStep.EMPTY)

    def test_loading_ends_when_the_weapon_is_full(self):
        held = HeldWeapon(Catalog.get("W1200"), ammo=6, loading=True)
        held.take_reload_step(ReloadStep.SHELL)
        self.assertEqual((held.ammo, held.loading), (7, False))


if __name__ == "__main__":
    unittest.main()
