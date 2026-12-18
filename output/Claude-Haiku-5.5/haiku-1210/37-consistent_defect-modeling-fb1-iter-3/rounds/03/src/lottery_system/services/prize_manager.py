"""Prize library management, avoidance configuration and ordering."""

import re

from lottery_system.constants import DEFAULT_PRIZES
from lottery_system.models import Prize

_LEVEL_KEYWORDS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
}


class PrizeManager:
    """Manages the ordered list of prizes."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, [], drawer)
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
        level: int | None = None,
    ) -> Prize:
        """Append a prize to the end of the lottery sequence."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if any(prize.name == name for prize in self._prizes):
            raise ValueError(f"Prize '{name}' already exists.")
        if not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        groups = list(dict.fromkeys(avoid_groups or []))
        drawer = associated_drawer.strip() if associated_drawer else None
        drawer = drawer or None
        prize_level = level if level is not None else self._infer_level(name)
        prize = Prize(
            name=name,
            quantity=quantity,
            avoid_groups=groups,
            associated_drawer=drawer,
            level=prize_level,
        )
        self._prizes.append(prize)
        return prize

    @staticmethod
    def _infer_level(name: str) -> int:
        lowered = name.lower()
        for keyword, level in _LEVEL_KEYWORDS.items():
            if re.search(rf"\b{keyword}\b", lowered):
                return level
        return 999

    def get_prizes(self) -> list[Prize]:
        """Return prizes in lottery sequence."""
        return list(self._prizes)

    def get_prize(self, index: int) -> Prize | None:
        """Return the prize at 1-based position, or None if out of range."""
        if 1 <= index <= len(self._prizes):
            return self._prizes[index - 1]
        return None

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order contains 1-based current positions in the new order."""
        count = len(self._prizes)
        if not all(isinstance(item, int) and not isinstance(item, bool) for item in order):
            return False
        if sorted(order) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
