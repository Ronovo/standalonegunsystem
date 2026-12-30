import threading
import time
from collections import OrderedDict
from dataclasses import dataclass
from itertools import groupby
from operator import attrgetter

from gunsystem import Catalog, Dice, FireMode, Weapon
from gunsystem.dummy import RANGES, Dummy
from gunsystem.simulation import MagazineResult, combine, run_magazines
from gunsystem.target import SIZES

MAGAZINES_PER_RANGE = 15
# The numbers the balance table can show: the attribute of a cell's total, and its label.
METRICS = {"accuracy": "Accuracy", "destroyed": "Dummies destroyed", "damage": "Damage"}
# Reports are kept for this many owners, dropping the one who ran a report longest ago.
MAX_OWNERS = 20


@dataclass(frozen=True)
class BalanceCell:
    """What one weapon did on one fire mode against one dummy size at one lane distance."""

    weapon: Weapon
    fire_mode: FireMode
    size: str
    distance: int
    magazines: list[MagazineResult]
    total: MagazineResult


@dataclass(frozen=True)
class BalanceResults:
    """The cells that match a filter and what they add up to. best and worst are by accuracy, among the cells that
    landed a hit."""

    cells: list[BalanceCell]
    summary: MagazineResult
    best: BalanceCell | None
    worst: BalanceCell | None
    no_hits: int


@dataclass(frozen=True)
class BalanceReport:
    """Every weapon and fire mode against every dummy size at every lane distance."""

    cells: list[BalanceCell]
    magazines: int
    finished: str
    seconds: float

    @classmethod
    def run(cls, magazines: int, dice: Dice) -> "BalanceReport":
        started = time.perf_counter()
        cells = []
        for weapon in Catalog.all():
            for fire_mode in weapon.fire_modes:
                for size in SIZES:
                    for distance in RANGES:
                        fired = run_magazines(weapon, magazines, Dummy(distance, size), fire_mode, dice)
                        cells.append(BalanceCell(weapon, fire_mode, size, distance, fired, combine(fired)))
        return cls(cells, magazines, time.strftime("%Y-%m-%d %H:%M:%S"), round(time.perf_counter() - started, 1))

    def table(self, size: str) -> list[tuple[Weapon, FireMode, list[BalanceCell]]]:
        """The cells for one dummy size as rows: a weapon and fire mode, then its cell at each lane distance."""
        cells = (cell for cell in self.cells if cell.size == size)
        return [
            (weapon, fire_mode, list(row))
            for (weapon, fire_mode), row in groupby(cells, key=attrgetter("weapon", "fire_mode"))
        ]

    def results(
        self, weapon: str | None = None, distance: int | None = None, size: str | None = None
    ) -> BalanceResults:
        cells = [
            cell
            for cell in self.cells
            if weapon in (None, cell.weapon.name) and distance in (None, cell.distance) and size in (None, cell.size)
        ]
        with_hits = [cell for cell in cells if cell.total.hits]
        accuracy = attrgetter("total.accuracy")
        return BalanceResults(
            cells=cells,
            summary=combine([cell.total for cell in cells]),
            best=max(with_hits, key=accuracy, default=None),
            worst=min(with_hits, key=accuracy, default=None),
            no_hits=len(cells) - len(with_hits),
        )


class BalanceReports:
    """The latest balance report of each owner, kept in memory. A run takes a few seconds of CPU, so only one runs
    at a time."""

    def __init__(self, keep: int = MAX_OWNERS):
        self._keep = keep
        self._reports: OrderedDict[str, BalanceReport] = OrderedDict()
        self._running = threading.Lock()

    def run(self, owner: str, magazines: int, dice: Dice) -> bool:
        """Runs a report and keeps it as the owner's latest. False when another report was already running."""
        if not self._running.acquire(blocking=False):
            return False
        try:
            report = BalanceReport.run(magazines, dice)
        finally:
            self._running.release()
        self._reports[owner] = report
        self._reports.move_to_end(owner)
        while len(self._reports) > self._keep:
            self._reports.popitem(last=False)
        return True

    def latest(self, owner: str | None) -> BalanceReport | None:
        return self._reports.get(owner)
