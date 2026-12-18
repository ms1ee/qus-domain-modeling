"""Prize library management and ordering."""

from lottery_system.default_data import DEFAULT_PRIZES
from lottery_system.models import Prize


class PrizeManager:
    """Maintains the ordered list of prizes for the lottery."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self):
        """Add the preset prize library. Returns a list of error messages."""
        errors = []
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, avoid_groups, drawer)
            except ValueError as exc:
                errors.append(f"Prize '{name}' skipped: {exc}")
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Append a prize to the end of the lottery sequence and return it."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(prize.name == name for prize in self._prizes):
            raise ValueError(f"A prize named '{name}' already exists.")
        groups = [group.strip() for group in (avoid_groups or []) if group and group.strip()]
        drawer = None
        if associated_drawer and associated_drawer.strip():
            drawer = associated_drawer.strip()
        prize = Prize(name, quantity, groups, drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self):
        """Return the prizes in lottery order (a shallow copy of the list)."""
        return list(self._prizes)

    def reorder_prizes(self, order):
        """Reorder prizes.

        order: list of 1-based current positions, in the desired new order.
        Returns True if the order is a valid permutation and was applied.
        """
        count = len(self._prizes)
        try:
            is_permutation = sorted(order) == list(range(1, count + 1))
        except TypeError:
            return False
        if len(order) != count or not is_permutation:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
