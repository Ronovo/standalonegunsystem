from dataclasses import dataclass


@dataclass(frozen=True)
class Size:
    label: str
    to_hit: float  # Multiplies the to-hit roll, so above 1 is harder to hit
    health: int


SIZES = {
    "s": Size("Small", 1.10, 125),
    "m": Size("Medium", 1.0, 200),
    "l": Size("Large", 0.90, 275),
}
# Added to the to-hit roll for a target behind cover, and for one on the move.
COVER = {"none": 0, "light": 10, "heavy": 25}
MOVING_PENALTY = 10


@dataclass
class Target:
    """Aim point for resolve_shot: distance in meters, a size code from SIZES and a cover code from COVER."""

    distance: int
    size: str = "m"
    cover: str = "none"
    moving: bool = False

    def __post_init__(self) -> None:
        if self.size not in SIZES:
            raise ValueError(f"Unknown target size: {self.size!r} (expected one of {', '.join(SIZES)})")
        if self.cover not in COVER:
            raise ValueError(f"Unknown cover: {self.cover!r} (expected one of {', '.join(COVER)})")
