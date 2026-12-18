"""Prize library management, avoidance groups and ordering."""

from __future__ import annotations

from lottery_system.models import (
    CHEN_QIXIAN,
    JIN_DUO,
    MA_JIAQI,
    Prize,
    normalize_text,
)

DEFAULT_PRIZES: list[tuple[str, int, str]] = [
    ("Third Prize - Movie Tickets", 10, CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 5, JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 2, MA_JIAQI),
]


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        existing = {normalize_text(prize.name) for prize in self._prizes}
        for name, quantity, drawer in DEFAULT_PRIZES:
            if normalize_text(name) in existing:
                errors.append(f"Prize already exists and was skipped: {name}")
                continue
            self.add_prize(name, quantity, [], drawer)
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        """Append a prize to the end of the lottery sequence."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")
        groups = [group.strip() for group in (avoid_groups or []) if group and group.strip()]
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        self._prizes.append(Prize(name, quantity, groups, drawer))

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        count = len(self._prizes)
        try:
            if sorted(order) != list(range(1, count + 1)):
                return False
        except TypeError:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
