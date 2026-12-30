from dataclasses import dataclass
from enum import Enum


class FireMode(Enum):
    SINGLE = "s"
    BURST = "3r"
    AUTO = "fa"

    @property
    def display_name(self) -> str:
        return {
            FireMode.SINGLE: "Single Shot",
            FireMode.BURST: "3 Round Burst",
            FireMode.AUTO: "Fully Automatic",
        }[self]


class ReloadStyle(Enum):
    MAGAZINE = "magazine"
    SHELL = "shell"
    REVOLVER = "revolver"

    @property
    def note(self) -> str:
        return {
            ReloadStyle.MAGAZINE: "Magazine fed: reloads in one go.",
            ReloadStyle.SHELL: "Tube fed: shells are loaded one at a time.",
            ReloadStyle.REVOLVER: "Revolver: empty the cylinder, then load rounds one at a time.",
        }[self]


class ReloadStep(Enum):
    EMPTY = "empty"
    MAGAZINE = "magazine"
    SHELL = "shell"
    ROUND = "round"

    @property
    def label(self) -> str:
        return {
            ReloadStep.EMPTY: "Empty cylinder",
            ReloadStep.MAGAZINE: "Reload magazine",
            ReloadStep.SHELL: "Load shell",
            ReloadStep.ROUND: "Load round",
        }[self]


LOADING_STEPS = {ReloadStyle.MAGAZINE: ReloadStep.MAGAZINE, ReloadStyle.SHELL: ReloadStep.SHELL,
                 ReloadStyle.REVOLVER: ReloadStep.ROUND}


@dataclass(frozen=True)
class WeaponType:
    class_name: str
    category: str
    # Added to the to-hit roll per 50m inside effective range; negative is a bonus.
    close_range_step: int = -5
    max_close_steps: int = 3
    # Scales how much a long string widens the spray; below 1 is easier to hold on target.
    spray_control: float = 1.0
    # Percent of hits that are critical.
    crit_chance: int = 2


@dataclass(frozen=True)
class Weapon:
    name: str
    max_ammo: int
    damage: int
    range_m: int
    max_range: int
    base_accuracy: int
    weapon_type: WeaponType
    fire_modes: tuple[FireMode, ...]
    reload_style: ReloadStyle
    rpm: int
    reload_seconds: float
    pellets: int = 1

    @property
    def rounds_per_pull(self) -> int:
        """Rounds one second on the trigger fires on full auto."""
        return max(1, round(self.rpm / 60))

    @property
    def full_reload_seconds(self) -> float:
        if self.reload_style is ReloadStyle.MAGAZINE:
            return self.reload_seconds
        return self.reload_seconds * self.max_ammo

    @property
    def reload_label(self) -> str:
        if self.reload_style is ReloadStyle.MAGAZINE:
            return f"{self.reload_seconds:g} s"
        each = "shell" if self.reload_style is ReloadStyle.SHELL else "round"
        return f"{self.reload_seconds:g} s per {each} ({self.full_reload_seconds:g} s from empty)"

    def fire_mode_names(self) -> str:
        return ", ".join(mode.display_name for mode in self.fire_modes)


class HeldWeapon:
    """One player's copy of a weapon: its ammo and whether a reload is under way. It starts unloaded."""

    def __init__(self, weapon: Weapon, ammo: int = 0, loading: bool = False):
        self.weapon = weapon
        self.ammo = ammo
        self.loading = loading

    def reload(self) -> None:
        self.ammo = self.weapon.max_ammo
        self.loading = False

    def load_round(self) -> bool:
        if self.ammo >= self.weapon.max_ammo:
            return False
        self.ammo += 1
        return True

    def unload(self) -> None:
        self.ammo = 0

    def next_reload_step(self) -> ReloadStep | None:
        """The next reload action: None when full, EMPTY when a revolver still holding rounds has to be emptied
        before loading."""
        if self.ammo == self.weapon.max_ammo:
            return None
        if self.weapon.reload_style is ReloadStyle.REVOLVER and self.ammo > 0 and not self.loading:
            return ReloadStep.EMPTY
        return LOADING_STEPS[self.weapon.reload_style]

    def take_reload_step(self, step: ReloadStep) -> None:
        """Empties the cylinder, loads a whole magazine, or loads one shell or round."""
        if step is ReloadStep.MAGAZINE:
            self.reload()
            return
        if step is ReloadStep.EMPTY:
            self.unload()
        else:
            self.load_round()
        self.loading = self.ammo < self.weapon.max_ammo

    def fire_shot(self) -> bool:
        """Spends a round if one is loaded. Firing ends a reload that was under way."""
        if self.ammo <= 0:
            return False
        self.ammo -= 1
        self.loading = False
        return True
