"""Prize library management, avoidance group configuration and ordering."""
from __future__ import annotations

from lottery_system import defaults
from lottery_system.models import Prize


class PrizeManager:
    """Maintains the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prizes. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, avoid, drawer in defaults.DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, list(avoid), drawer)
            except ValueError as exc:
                errors.append(f"Prize '{name}': {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        """Append a prize to the end of the lottery sequence."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("prize name cannot be empty.")
        if any(p.name == clean_name for p in self._prizes):
            raise ValueError(f"a prize named '{clean_name}' already exists.")
        if not isinstance(quantity, int) or quantity < 1:
            raise ValueError("quantity must be a positive integer.")
        groups = self._clean_groups(avoid_groups)
        drawer = associated_drawer.strip() if associated_drawer else None
        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=groups,
            associated_drawer=drawer or None,
        )
        self._prizes.append(prize)
        return prize

    def set_avoid_groups(self, prize_name: str, groups: list[str] | None) -> bool:
        """Replace the avoidance groups of an existing prize."""
        for prize in self._prizes:
            if prize.name == prize_name:
                prize.avoid_groups = self._clean_groups(groups)
                return True
        return False

    def get_prizes(self) -> list[Prize]:
        """Return the prizes in lottery order (a shallow copy of the list)."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes.

        `order` contains 1-based current positions in the desired new order,
        e.g. [3, 1, 2] means the 3rd prize becomes first, then 1st, then 2nd.
        Returns False if `order` is not a valid permutation.
        """
        n = len(self._prizes)
        if sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[pos - 1] for pos in order]
        return True

    @staticmethod
    def _clean_groups(groups: list[str] | None) -> list[str]:
        cleaned: list[str] = []
        for group in groups or []:
            text = group.strip()
            if text and text not in cleaned:
                cleaned.append(text)
        return cleaned
