"""Prize library management."""

from lottery_system.defaults import DEFAULT_PRIZES
from lottery_system.models import Prize


class PrizeManager:
    """Manages the ordered prize library."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Load preset prizes. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, avoid_groups, drawer)
            except ValueError as exc:
                errors.append(f"{name}: {exc}")
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None) -> Prize:
        """Add a prize to the end of the library. Raises ValueError on invalid input."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        if self._find_index(clean_name) is not None:
            raise ValueError(f"Prize '{clean_name}' already exists.")
        try:
            qty = int(quantity)
        except (TypeError, ValueError):
            raise ValueError("Quantity must be a positive integer.") from None
        if qty <= 0:
            raise ValueError("Quantity must be a positive integer.")

        groups: list[str] = []
        for group in avoid_groups or []:
            cleaned = (group or "").strip()
            if cleaned and cleaned not in groups:
                groups.append(cleaned)

        drawer = (associated_drawer or "").strip() or None
        prize = Prize(name=clean_name, quantity=qty, avoid_groups=groups,
                      associated_drawer=drawer)
        self._prizes.append(prize)
        return prize

    def set_avoid_groups(self, prize_name, groups) -> bool:
        """Replace the avoidance groups of an existing prize."""
        index = self._find_index(prize_name)
        if index is None:
            return False
        cleaned: list[str] = []
        for group in groups or []:
            value = (group or "").strip()
            if value and value not in cleaned:
                cleaned.append(value)
        self._prizes[index].avoid_groups = cleaned
        return True

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes.

        order: 1-based current positions; order[k] is the current position of
        the prize that should become the (k+1)-th prize. Must be a permutation.
        """
        n = len(self._prizes)
        try:
            values = [int(v) for v in order]
        except (TypeError, ValueError):
            return False
        if len(values) != n or sorted(values) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in values]
        return True

    def _find_index(self, name) -> int | None:
        key = " ".join(str(name).split()).casefold()
        for index, prize in enumerate(self._prizes):
            if " ".join(prize.name.split()).casefold() == key:
                return index
        return None
