from dataclasses import dataclass, field

from gunsystem.target import SIZES, Target

RANGES = (50, 100, 150, 200, 300, 400, 500)


@dataclass
class Dummy(Target):
    health: int = field(init=False)

    def __post_init__(self) -> None:
        super().__post_init__()
        self.health = self.max_health

    @property
    def max_health(self) -> int:
        return SIZES[self.size].health

    @property
    def size_label(self) -> str:
        return SIZES[self.size].label

    def take_damage(self, damage: int) -> None:
        self.health = max(self.health - damage, 0)

    def reset_health(self) -> None:
        self.health = self.max_health

    def is_destroyed(self) -> bool:
        return self.health <= 0
