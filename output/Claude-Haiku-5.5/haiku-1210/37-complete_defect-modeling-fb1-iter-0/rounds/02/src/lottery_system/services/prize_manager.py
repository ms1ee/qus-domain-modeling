"""Prize library management and round ordering."""

from __future__ import annotations

from lottery_system.data.defaults import DEFAULT_PRIZES
from lottery_system.models import Prize


class PrizeManager:
    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity)
            except ValueError as exc:
                errors.append(f"{name}: {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        """Add a prize to the end of the lottery sequence."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if any(prize.name == clean_name for prize in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")

        groups: list[str] = []
        for group in avoid_groups or []:
            group = (group or "").strip()
            if group and group not in groups:
                groups.append(group)

        drawer = (associated_drawer or "").strip() or None
        self._prizes.append(Prize(clean_name, quantity, groups, drawer))

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery sequence."""
        return list(self._prizes)

    def set_avoid_groups(self, position: int, groups: list[str]) -> bool:
        """Set avoidance groups of the prize at 1-based position."""
        if not isinstance(position, int) or not 1 <= position <= len(self._prizes):
            return False
        clean: list[str] = []
        for group in groups:
            group = (group or "").strip()
            if group and group not in clean:
                clean.append(group)
        self._prizes[position - 1].avoid_groups = clean
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order holds 1-based current positions in the new order."""
        try:
            is_permutation = sorted(order) == list(range(1, len(self._prizes) + 1))
        except TypeError:
            return False
        if not is_permutation:
            return False
        self._prizes = [self._prizes[index - 1] for index in order]
        return True
