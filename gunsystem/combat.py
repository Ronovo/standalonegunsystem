import random
from dataclasses import dataclass

from gunsystem.target import COVER, MOVING_PENALTY, SIZES, Target
from gunsystem.weapon import HeldWeapon, Weapon, WeaponType

BAND_M = 50
MIN_DAMAGE = 25
# A to-hit roll at or under NATURAL_HIT always lands and one at or over NATURAL_MISS never does.
NATURAL_HIT = 2
NATURAL_MISS = 99
# Percent of the base damage a hit does, rolled per hit.
DAMAGE_SPREAD = (85, 115)
# (shots in the string above which it applies, roll multiplier), widest spray first.
SPRAY_TIERS = ((30, 10), (10, 5), (7, 2), (3, 1.5), (1, 1.2))


class Dice:
    """The rolls behind a shot, one per question. Subclass it to fix the answers."""

    def __init__(self, rng: random.Random | None = None):
        self._rng = rng or random.Random()

    def to_hit(self) -> int:
        """1-100, rolled once for each pellet."""
        return self._rng.randint(1, 100)

    def damage_percent(self) -> int:
        return self._rng.randint(*DAMAGE_SPREAD)

    def is_critical(self, crit_chance: int) -> bool:
        return self._rng.randint(1, 100) <= crit_chance

    def critical_multiplier(self) -> int:
        return 3 if self._rng.randint(1, 100) > 20 else 2


_DICE = Dice()


@dataclass(frozen=True)
class ShotResult:
    hit: bool
    damage: int
    critical: bool
    remaining_ammo: int
    fired: bool
    pellets_hit: int = 0


def bands(meters: int) -> int:
    """Whole 50 m bands in a distance; none for a negative one."""
    return max(0, meters) // BAND_M


def apply_spray(base_result: float, shots_in_string: int, control: float = 1.0) -> float:
    for above, multiplier in SPRAY_TIERS:
        if shots_in_string > above:
            return base_result * (1 + (multiplier - 1) * control)
    return base_result


def apply_size_modifier(size: str, base_result: float) -> float:
    return base_result * SIZES[size].to_hit


def apply_range_modifier(distance: int, range_m: int, weapon_type: WeaponType, base_result: float) -> float:
    if distance < range_m:
        steps = min(bands(range_m - distance), weapon_type.max_close_steps)
        return base_result + weapon_type.close_range_step * steps
    return base_result + 10 * bands(distance - range_m)


def apply_cover_modifier(target: Target, base_result: float) -> float:
    return base_result + COVER[target.cover] + (MOVING_PENALTY if target.moving else 0)


def compute_damage(distance: int, range_m: int, max_range: int, weapon_damage: int) -> int:
    """Full damage out to range_m, then a straight line down to MIN_DAMAGE at max_range, in 50 m bands."""
    total = bands(max_range - range_m)
    if total == 0:
        return weapon_damage
    far = min(bands(distance - range_m), total)
    floor = min(MIN_DAMAGE, weapon_damage)
    return round(weapon_damage - (weapon_damage - floor) * far / total)


def lands(roll: int, weapon: Weapon, target: Target, shots_in_string: int = 1) -> bool:
    """Whether a to-hit roll of 1-100 lands once spray, size, range and cover have moved it."""
    if roll <= NATURAL_HIT:
        return True
    if roll >= NATURAL_MISS:
        return False
    result = apply_spray(float(roll), shots_in_string, weapon.weapon_type.spray_control)
    result = apply_size_modifier(target.size, result)
    result = apply_range_modifier(target.distance, weapon.range_m, weapon.weapon_type, result)
    result = apply_cover_modifier(target, result)
    return result <= weapon.base_accuracy


def _pellet_chance(weapon: Weapon, target: Target, shots_in_string: int = 1) -> float:
    return sum(lands(roll, weapon, target, shots_in_string) for roll in range(1, 101)) / 100


def hit_chance(weapon: Weapon, target: Target, shots_in_string: int = 1) -> float:
    """The chance (0-1) that a shot lands, worked out from the same modifiers resolve_shot rolls against. A
    shotgun shot lands when any of its pellets does."""
    if target.distance > weapon.max_range:
        return 0.0
    return 1 - (1 - _pellet_chance(weapon, target, shots_in_string)) ** weapon.pellets


def damage_at(weapon: Weapon, distance: int) -> int:
    """What a hit does on average at this distance, before the damage roll: the banded damage, and for a shotgun
    the share of pellets that land on a medium target in the open. Nothing past max range."""
    if distance > weapon.max_range:
        return 0
    damage = compute_damage(distance, weapon.range_m, weapon.max_range, weapon.damage)
    if weapon.pellets == 1:
        return damage
    return round(damage * _pellet_chance(weapon, Target(distance)))


def resolve_shot(
    held: HeldWeapon,
    target: Target,
    shots_in_string: int = 1,
    dice: Dice | None = None,
) -> ShotResult:
    """Fire one round if ammo remains. Out of max range is a miss. A shotgun does the share of its damage that
    its pellets land."""
    dice = dice or _DICE
    weapon = held.weapon
    if not held.fire_shot():
        return _miss(held, fired=False)
    if target.distance > weapon.max_range:
        return _miss(held)

    pellets_hit = sum(lands(dice.to_hit(), weapon, target, shots_in_string) for _ in range(weapon.pellets))
    if pellets_hit == 0:
        return _miss(held)

    damage = compute_damage(target.distance, weapon.range_m, weapon.max_range, weapon.damage)
    damage = round(damage * pellets_hit / weapon.pellets * dice.damage_percent() / 100)
    critical = dice.is_critical(weapon.weapon_type.crit_chance)
    if critical:
        damage *= dice.critical_multiplier()
    return ShotResult(
        hit=True, damage=damage, critical=critical, remaining_ammo=held.ammo, fired=True,
        pellets_hit=pellets_hit,
    )


def _miss(held: HeldWeapon, fired: bool = True) -> ShotResult:
    return ShotResult(hit=False, damage=0, critical=False, remaining_ammo=held.ammo, fired=fired)
