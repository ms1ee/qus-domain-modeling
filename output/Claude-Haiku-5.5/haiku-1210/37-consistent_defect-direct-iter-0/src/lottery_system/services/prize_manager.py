"""Prize library management and ordering."""

from __future__ import annotations

from lottery_system.constants import LOTTERY_PERSONS  # noqa: F401  (documented drawers)
from lottery_system.models import Prize


DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]


class PrizeManager:
    """Manages the ordered list of prizes."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity)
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
        """Add a prize at the end of the lottery sequence."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if any(p.name.lower() == clean_name.lower() for p in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")

        groups = self._clean_groups(avoid_groups)
        drawer = associated_drawer.strip() if associated_drawer else None
        if not drawer:
            drawer = None

        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=groups,
            associated_drawer=drawer,
        )
        self._prizes.append(prize)
        return prize

    def set_avoid_groups(self, prize_name: str, avoid_groups: list[str] | None) -> None:
        """Replace the avoidance groups of an existing prize."""
        prize = self._find(prize_name)
        if prize is None:
            raise KeyError(f"Prize '{prize_name}' not found.")
        prize.avoid_groups = self._clean_groups(avoid_groups)

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery order (a shallow copy of the list)."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` contains 1-based current positions in the new order."""
        n = len(self._prizes)
        if not isinstance(order, (list, tuple)):
            return False
        if not all(isinstance(i, int) and not isinstance(i, bool) for i in order):
            return False
        if sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in order]
        return True

    def _find(self, prize_name: str) -> Prize | None:
        for prize in self._prizes:
            if prize.name == prize_name:
                return prize
        return None

    @staticmethod
    def _clean_groups(avoid_groups: list[str] | None) -> list[str]:
        if not avoid_groups:
            return []
        cleaned: list[str] = []
        for group in avoid_groups:
            if not isinstance(group, str):
                continue
            text = group.strip()
            if text and text not in cleaned:
                cleaned.append(text)
        return cleaned
