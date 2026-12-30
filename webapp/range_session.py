from dataclasses import dataclass, field

from gunsystem import Catalog, Dice, FireMode, HeldWeapon, ReloadStep, Weapon, hit_chance
from gunsystem.dummy import RANGES, Dummy
from gunsystem.simulation import pull_trigger, rounds_for_pull

LOG_LENGTH = 6
LOG_KEYS = {"mode", "distance", "marks", "hits", "damage", "pellets"}
FIRE_LABELS = {FireMode.SINGLE: "a shot", FireMode.BURST: "a 3 round burst", FireMode.AUTO: "a string"}
RELOAD_MESSAGES = {
    ReloadStep.EMPTY: "Gun unloaded. Load rounds one at a time.",
    ReloadStep.MAGAZINE: "Weapon is reloaded!",
    ReloadStep.SHELL: "One shell loaded. {left} remaining.",
    ReloadStep.ROUND: "One bullet loaded. {left} remaining.",
}
# A dummy's drawn height in pixels at the nearest lane distance. At the farthest it is drawn FAR_SHRINK smaller.
DUMMY_HEIGHTS = {"s": 110, "m": 150, "l": 190}
FAR_SHRINK = 0.55


def _check(ok: bool) -> None:
    if not ok:
        raise ValueError("not a saved range")


def _pick_up(weapon: Weapon) -> tuple[HeldWeapon, FireMode, int]:
    """A weapon as it is first held: loaded, on its first fire mode, with one second of full auto dialled in."""
    held = HeldWeapon(weapon)
    held.reload()
    return held, weapon.fire_modes[0], rounds_for_pull(weapon, FireMode.AUTO)


@dataclass
class RangeSession:
    """One player's time on the range: the held weapon, the dummy, the fire mode and the shot log. It is built
    from saved state and turned back into it, and does not know where that state is kept."""

    held: HeldWeapon
    fire_mode: FireMode
    rounds: int
    dummy: Dummy
    pulls: int = 0
    log: list[dict] = field(default_factory=list)
    # Dummies this object's trigger pulls destroyed, for whoever keeps the destroyed count.
    dummies_destroyed: int = field(default=0, init=False)

    @classmethod
    def enter(cls, weapon: Weapon, size: str, distance: int) -> "RangeSession":
        return cls(*_pick_up(weapon), Dummy(distance, size))

    @classmethod
    def from_state(cls, state: dict) -> "RangeSession | None":
        """The range session a saved state describes, or None when a key is missing or holds a value that could
        not have been saved."""
        try:
            weapon = Catalog.get(state["weapon"])
            dummy = Dummy(state["distance"], state["size"])
            fire_mode = FireMode(state["mode"])
            _check(fire_mode in weapon.fire_modes and dummy.distance in RANGES)
            _check(type(state["reloading"]) is bool)
            for key, most in (("ammo", weapon.max_ammo), ("health", dummy.max_health), ("rounds", weapon.max_ammo),
                              ("pulls", float("inf"))):
                _check(type(state[key]) is int and 0 <= state[key] <= most)
            _check(type(state["log"]) is list and all(LOG_KEYS <= entry.keys() for entry in state["log"]))
        except (KeyError, ValueError, TypeError, AttributeError):
            return None
        dummy.health = state["health"]
        held = HeldWeapon(weapon, state["ammo"], state["reloading"])
        return cls(held, fire_mode, state["rounds"], dummy, state["pulls"], state["log"])

    def to_state(self) -> dict:
        return {
            "weapon": self.held.weapon.name,
            "ammo": self.held.ammo,
            "mode": self.fire_mode.value,
            "reloading": self.held.loading,
            "size": self.dummy.size,
            "distance": self.dummy.distance,
            "health": self.dummy.health,
            "log": self.log,
            "pulls": self.pulls,
            "rounds": self.rounds,
        }

    def view(self) -> dict:
        """Everything the range page shows about this session."""
        weapon, dummy = self.held.weapon, self.dummy
        step = self.held.next_reload_step()
        far = (dummy.distance - RANGES[0]) / (RANGES[-1] - RANGES[0])
        return {
            "weapon": weapon,
            "ammo": self.held.ammo,
            "fire_mode": self.fire_mode,
            "fire_label": FIRE_LABELS[self.fire_mode],
            "rounds": rounds_for_pull(weapon, self.fire_mode, self.rounds),
            "reload_label": step.label if step else None,
            "hit_percent": round(hit_chance(weapon, dummy) * 100),
            "dummy": {
                "size": dummy.size,
                "size_label": dummy.size_label,
                "distance": dummy.distance,
                "health": dummy.health,
                "max_health": dummy.max_health,
                "destroyed": dummy.is_destroyed(),
                "far": far,
                "height": round(DUMMY_HEIGHTS[dummy.size] * (1 - FAR_SHRINK * far)),
            },
            "log": self.log,
            "pulls": self.pulls,
        }

    def live_state(self) -> dict:
        """What the live range page needs to play a pull."""
        dummy = self.dummy
        return {
            "weapon": {"ammo": self.held.ammo, "max_ammo": self.held.weapon.max_ammo},
            "dummy": {"health": dummy.health, "max_health": dummy.max_health, "destroyed": dummy.is_destroyed()},
            "pulls": self.pulls,
            "last_pull": self.log[0] if self.log else None,
        }

    def equip(self, weapon: Weapon) -> str:
        self.held, self.fire_mode, self.rounds = _pick_up(weapon)
        return f"Switched to the {weapon.name}."

    def set_fire_mode(self, value: str) -> str:
        """Switch to the fire mode with this code, or to the weapon's next one for "next"."""
        modes = self.held.weapon.fire_modes
        if value == "next":
            self.fire_mode = modes[(modes.index(self.fire_mode) + 1) % len(modes)]
        elif value in [mode.value for mode in modes]:
            self.fire_mode = FireMode(value)
        else:
            return "That fire mode is not available on this weapon."
        return "Fire mode is now " + self.fire_mode.display_name

    def move_dummy(self, distance: int) -> str:
        self.dummy.distance = distance
        return f"Dummy has been set to range of {distance}"

    def new_dummy(self, size: str) -> str:
        if not self.dummy.is_destroyed():
            return "Finish off the current dummy first."
        self.dummy = Dummy(self.dummy.distance, size)
        return f"New {self.dummy.size_label.lower()} dummy set up at {self.dummy.distance} m."

    def fire(self, requested: int, dice: Dice) -> str | None:
        """Pull the trigger once. Returns a message when the shot could not be taken."""
        if self.dummy.is_destroyed():
            return "The dummy is already destroyed. Set up a new one."
        if self.held.ammo == 0:
            return "Out of Ammo! Try Reloading."
        if self.fire_mode is FireMode.AUTO:
            self.rounds = rounds_for_pull(self.held.weapon, self.fire_mode, requested)
        shots = pull_trigger(self.held, self.dummy, self.fire_mode, requested, dice)
        self.pulls += 1
        entry = {
            "mode": self.fire_mode.display_name,
            "distance": self.dummy.distance,
            "marks": "".join("*" if r.critical else "+" if r.hit else "-" for r, _ in shots),
            "hits": sum(r.hit for r, _ in shots),
            "damage": sum(r.damage for r, _ in shots),
            "pellets": self.held.weapon.pellets,
            "shots": [[r.damage, health, r.pellets_hit] for r, health in shots],
        }
        older = [{key: value for key, value in e.items() if key != "shots"} for e in self.log]
        self.log = [entry] + older[: LOG_LENGTH - 1]
        if self.dummy.is_destroyed():
            self.dummies_destroyed += 1
        return None

    def reload(self) -> str:
        step = self.held.next_reload_step()
        if step is None:
            return "Ammo already full. No need to reload."
        self.held.take_reload_step(step)
        return RELOAD_MESSAGES[step].format(left=self.held.weapon.max_ammo - self.held.ammo)
