from dataclasses import dataclass

from gunsystem import Dice, FireMode, HeldWeapon, ShotResult, Weapon, resolve_shot
from gunsystem.dummy import Dummy

AUTO_MIN_ROUNDS = 2


@dataclass
class MagazineResult:
    hits: int = 0
    misses: int = 0
    destroyed: int = 0
    damage: int = 0
    crits: int = 0

    @property
    def shots(self) -> int:
        return self.hits + self.misses

    @property
    def accuracy(self) -> float:
        return round(self.hits / self.shots * 100, 2) if self.shots else 0.0


def combine(magazines: list[MagazineResult]) -> MagazineResult:
    return MagazineResult(
        hits=sum(m.hits for m in magazines),
        misses=sum(m.misses for m in magazines),
        destroyed=sum(m.destroyed for m in magazines),
        damage=sum(m.damage for m in magazines),
        crits=sum(m.crits for m in magazines),
    )


def rounds_for_pull(weapon: Weapon, fire_mode: FireMode, requested: int | None = None) -> int:
    """Rounds one trigger pull fires from a full weapon: 1 on single, 3 on burst, and on full auto the number
    asked for, kept between AUTO_MIN_ROUNDS and a magazine. Asking for none means one second of fire."""
    if fire_mode is FireMode.SINGLE:
        return 1
    if fire_mode is FireMode.BURST:
        return 3
    if requested is None:
        requested = weapon.rounds_per_pull
    return min(max(requested, AUTO_MIN_ROUNDS), weapon.max_ammo)


def pull_trigger(
    held: HeldWeapon, dummy: Dummy, fire_mode: FireMode, requested: int | None = None, dice: Dice | None = None
) -> list[tuple[ShotResult, int]]:
    """Fire one trigger pull at the dummy, stopping early when the weapon runs dry or the dummy is destroyed. The
    string is counted from 1 on every pull. Returns each shot with the dummy's health after it."""
    shots = []
    rounds = min(rounds_for_pull(held.weapon, fire_mode, requested), held.ammo)
    for shots_in_string in range(1, rounds + 1):
        result = resolve_shot(held, dummy, shots_in_string, dice)
        if result.hit:
            dummy.take_damage(result.damage)
        shots.append((result, dummy.health))
        if dummy.is_destroyed():
            break
    return shots


def run_magazines(
    weapon: Weapon, magazine_count: int, dummy: Dummy, fire_mode: FireMode, dice: Dice | None = None
) -> list[MagazineResult]:
    """Load the weapon and empty it at the dummy, magazine_count times. A destroyed dummy is stood back up."""
    held = HeldWeapon(weapon)
    dummy.reset_health()
    magazines = []
    for _ in range(magazine_count):
        held.reload()
        magazine = MagazineResult()
        while held.ammo > 0:
            for result, _ in pull_trigger(held, dummy, fire_mode, dice=dice):
                if result.hit:
                    magazine.hits += 1
                    magazine.crits += result.critical
                    magazine.damage += result.damage
                else:
                    magazine.misses += 1
            if dummy.is_destroyed():
                magazine.destroyed += 1
                dummy.reset_health()
        magazines.append(magazine)
    return magazines
