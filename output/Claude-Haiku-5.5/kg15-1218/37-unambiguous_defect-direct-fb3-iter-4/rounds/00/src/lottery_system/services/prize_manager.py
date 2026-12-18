"""Prize library management, avoidance groups and ordering."""

from lottery_system.default_data import DEFAULT_PRIZES
from lottery_system.models import Prize


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, avoid, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, list(avoid), drawer)
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Append a new prize. Raises ValueError on invalid input."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError(f"Invalid quantity for prize '{name}': must be a positive integer.")
        if any(p.name == name for p in self._prizes):
            raise ValueError(f"Prize '{name}' already exists.")
        drawer = associated_drawer.strip() if associated_drawer else None
        self._prizes.append(
            Prize(
                name=name,
                quantity=quantity,
                avoid_groups=list(avoid_groups or []),
                associated_drawer=drawer or None,
            )
        )

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery sequence."""
        return list(self._prizes)

    def set_avoid_groups(self, index: int, groups: list[str]) -> bool:
        """Set avoidance groups for the prize at 1-based index."""
        if not isinstance(index, int) or not 1 <= index <= len(self._prizes):
            return False
        self._prizes[index - 1].avoid_groups = list(groups)
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order contains 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            order_list = list(order)
        except TypeError:
            return False
        if len(order_list) != n:
            return False
        if not all(isinstance(i, int) and not isinstance(i, bool) for i in order_list):
            return False
        if sorted(order_list) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in order_list]
        return True
