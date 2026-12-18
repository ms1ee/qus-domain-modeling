"""Prize library management, avoidance rules and ordering."""
from __future__ import annotations

from lottery_system.models import CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI, Prize, normalize

DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 5, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, ["Marketing Department"], JIN_DUO),
    ("Technology Department Exclusive Coupon", 2, ["Product Department"], None),
    ("First Prize - 1 Day Annual Leave", 1, ["Technology Department"], MA_JIAQI),
]


class PrizeManager:
    """Manages the prize library and lottery round order."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Load the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, avoid, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, list(avoid), drawer)
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        """Add a prize to the end of the lottery sequence."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")
        if any(normalize(existing.name) == normalize(name) for existing in self._prizes):
            raise ValueError(f"Prize '{name}' already exists.")
        groups: list[str] = []
        for group in avoid_groups or []:
            cleaned = (group or "").strip()
            if cleaned and cleaned not in groups:
                groups.append(cleaned)
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        prize = Prize(name=name, quantity=quantity, avoid_groups=groups, associated_drawer=drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery sequence."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order[i] is the 1-based current position placed at slot i+1."""
        n = len(self._prizes)
        try:
            ints = [int(value) for value in order]
        except (TypeError, ValueError):
            return False
        if sorted(ints) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in ints]
        return True
