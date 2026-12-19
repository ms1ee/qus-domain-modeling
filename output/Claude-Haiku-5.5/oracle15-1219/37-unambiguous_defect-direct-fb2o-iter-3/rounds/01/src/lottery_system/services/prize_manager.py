"""Prize library management, avoidance group configuration and ordering."""

from lottery_system.common import DEFAULT_PRIZES, normalize
from lottery_system.models import Prize


class PrizeManager:
    """Manages the list of prizes and their lottery sequence."""

    def __init__(self):
        self._prizes = []

    def load_default_prizes(self):
        """Load the preset prize library. Returns a list of error messages."""
        errors = []
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, list(avoid_groups), drawer)
            except ValueError as exc:
                errors.append(f"Prize Error: {name}: {exc}")
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Add a prize at the end of the sequence and return it.

        Raises ValueError for invalid input.
        """
        name = (name or "").strip()
        if not name:
            raise ValueError("prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("quantity must be a positive integer.")
        if any(normalize(p.name) == normalize(name) for p in self._prizes):
            raise ValueError(f"prize '{name}' already exists.")

        groups = self._clean_groups(avoid_groups)
        drawer = (associated_drawer or "").strip() or None
        prize = Prize(name=name, quantity=quantity, avoid_groups=groups,
                      associated_drawer=drawer)
        self._prizes.append(prize)
        return prize

    def set_avoid_groups(self, name, avoid_groups):
        """Replace the avoidance groups of the named prize. Returns success flag."""
        for prize in self._prizes:
            if normalize(prize.name) == normalize(name):
                prize.avoid_groups = self._clean_groups(avoid_groups)
                return True
        return False

    def get_prizes(self):
        """Return the prizes in the current lottery sequence."""
        return list(self._prizes)

    def reorder_prizes(self, order):
        """Reorder prizes using 1-based current positions in the new order.

        Returns True on success, False if the order is not a valid permutation.
        """
        count = len(self._prizes)
        if not isinstance(order, (list, tuple)) or len(order) != count:
            return False
        if not all(isinstance(i, int) and not isinstance(i, bool) for i in order):
            return False
        if sorted(order) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in order]
        return True

    @staticmethod
    def _clean_groups(groups):
        """Strip, de-duplicate (case-insensitively) and drop empty group names."""
        cleaned = []
        seen = set()
        for group in groups or []:
            text = (group or "").strip()
            key = normalize(text)
            if text and key not in seen:
                seen.add(key)
                cleaned.append(text)
        return cleaned
