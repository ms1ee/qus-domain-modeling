"""Prize library management and ordering."""
from __future__ import annotations

from lottery_system.data.default_data import DEFAULT_PRIZES
from lottery_system.models import Prize


class PrizeManager:
    """Manages the prize list and the lottery round sequence."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            if any(prize.name == name for prize in self._prizes):
                errors.append(f"Duplicate Prize: '{name}' already exists and was skipped.")
                continue
            self._prizes.append(Prize(name=name, quantity=quantity))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        """Append a custom prize to the end of the round sequence."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        self._prizes.append(
            Prize(
                name=clean_name,
                quantity=quantity,
                avoid_groups=list(avoid_groups) if avoid_groups else [],
                associated_drawer=associated_drawer or None,
            )
        )

    def get_prizes(self) -> list[Prize]:
        """Return prizes in the current lottery round order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. ``order`` contains 1-based current positions in the new order."""
        count = len(self._prizes)
        try:
            normalized = [int(item) for item in order]
        except (TypeError, ValueError):
            return False
        if sorted(normalized) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in normalized]
        return True
