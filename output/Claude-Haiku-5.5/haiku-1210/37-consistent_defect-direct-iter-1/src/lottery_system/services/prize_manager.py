"""Prize library management, avoidance configuration and round ordering."""

from ..config import DEFAULT_PRIZES
from ..models import Prize


def _norm(text: str) -> str:
    return " ".join(text.split()).casefold()


class PrizeManager:
    """Manages the ordered list of prizes (one prize per lottery round)."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, drawer in DEFAULT_PRIZES:
            if self._find(name) is not None:
                errors.append(f"Prize already exists: {name}")
                continue
            self._prizes.append(Prize(name, quantity, [], drawer))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        """Append a custom prize. Raises ValueError on invalid input."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if self._find(name) is not None:
            raise ValueError(f"Prize already exists: {name}")

        groups: list[str] = []
        for group in avoid_groups or []:
            group = (group or "").strip()
            if group and group not in groups:
                groups.append(group)

        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        self._prizes.append(Prize(name, quantity, groups, drawer))

    def get_prizes(self) -> list[Prize]:
        """Return prizes in lottery round order."""
        return list(self._prizes)

    def remove_prize(self, position: int) -> bool:
        """Remove the prize at 1-based position. Returns False if invalid."""
        if not isinstance(position, int) or not 1 <= position <= len(self._prizes):
            return False
        del self._prizes[position - 1]
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes.

        order: 1-based current positions, listed in the new order.
        Example: [2, 1, 3] moves the second prize to the front.
        Returns False if order is not a permutation of current positions.
        """
        n = len(self._prizes)
        try:
            if sorted(order) != list(range(1, n + 1)):
                return False
        except TypeError:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True

    def _find(self, name: str) -> Prize | None:
        key = _norm(name)
        for prize in self._prizes:
            if _norm(prize.name) == key:
                return prize
        return None
