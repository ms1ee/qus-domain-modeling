"""Prize library management and prize ordering."""

from __future__ import annotations

from ..models import Prize

DEFAULT_PRIZES: list[tuple[str, int]] = [
    ("Third Prize - Movie Tickets", 10),
    ("Second Prize - Shopping Cards", 5),
    ("First Prize - 1 Day Annual Leave", 2),
]


class PrizeManager:
    """Keeps the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prizes. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            if self._find_index(name) is not None:
                errors.append(f"Prize already exists, skipped: '{name}'")
                continue
            self._prizes.append(Prize(name, quantity, [], None))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        """Add a custom prize. Raises ValueError on invalid input."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if self._find_index(name) is not None:
            raise ValueError(f"A prize named '{name}' already exists.")
        groups = self._clean_groups(avoid_groups)
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        self._prizes.append(Prize(name, quantity, groups, drawer))

    def update_rules(
        self,
        index: int,
        avoid_groups: list[str] | None,
        associated_drawer: str | None,
    ) -> bool:
        """Update avoidance groups and lottery person of the prize at a 0-based index."""
        if index < 0 or index >= len(self._prizes):
            return False
        prize = self._prizes[index]
        prize.avoid_groups = self._clean_groups(avoid_groups)
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        prize.associated_drawer = drawer
        return True

    def get_prizes(self) -> list[Prize]:
        """Return the prizes in current lottery order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes.

        order contains 1-based current positions in the desired new order.
        Returns False if order is not a permutation of 1..n.
        """
        n = len(self._prizes)
        if not all(isinstance(i, int) and not isinstance(i, bool) for i in order):
            return False
        if len(order) != n or sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in order]
        return True

    def _find_index(self, name: str) -> int | None:
        key = name.casefold()
        for index, prize in enumerate(self._prizes):
            if prize.name.casefold() == key:
                return index
        return None

    @staticmethod
    def _clean_groups(groups: list[str] | None) -> list[str]:
        result: list[str] = []
        for group in groups or []:
            cleaned = group.strip() if group else ""
            if cleaned and cleaned not in result:
                result.append(cleaned)
        return result
