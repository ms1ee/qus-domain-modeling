"""Prize library management and lottery round ordering."""

from __future__ import annotations

from lottery_system.config import DEFAULT_PRIZES
from lottery_system.models import Prize


class PrizeManager:
    """Maintains the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Load the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for item in DEFAULT_PRIZES:
            try:
                self.add_prize(
                    item["name"],
                    item["quantity"],
                    list(item.get("avoid_groups", [])),
                    item.get("associated_drawer"),
                )
            except ValueError as exc:
                errors.append(f"Default prize '{item.get('name')}': {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        """Add a prize at the end of the lottery sequence.

        Raises ValueError on invalid input.
        """
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        if any(prize.name == clean_name for prize in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")

        groups: list[str] = []
        for group in avoid_groups or []:
            group_name = str(group).strip()
            if group_name and group_name not in groups:
                groups.append(group_name)

        drawer = None
        if associated_drawer is not None and str(associated_drawer).strip():
            drawer = str(associated_drawer).strip()

        self._prizes.append(Prize(clean_name, quantity, groups, drawer))

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery sequence."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes.

        `order` holds 1-based current positions in the desired new sequence.
        Returns False (and leaves the order unchanged) if `order` is not a
        permutation of 1..n.
        """
        n = len(self._prizes)
        try:
            values = list(order)
        except TypeError:
            return False
        if len(values) != n:
            return False
        if any(isinstance(v, bool) or not isinstance(v, int) for v in values):
            return False
        if sorted(values) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in values]
        return True
