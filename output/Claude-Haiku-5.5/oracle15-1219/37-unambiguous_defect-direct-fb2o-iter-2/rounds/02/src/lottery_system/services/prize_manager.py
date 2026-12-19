"""Prize library management and lottery ordering."""

from lottery_system.models import Prize


# Preset prize library in default addition order.
DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]


class PrizeManager:
    """Maintains the ordered list of prizes for the lottery."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self):
        """Add the preset prizes. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            if self._find(name) is not None:
                continue
            try:
                self.add_prize(name, quantity)
            except ValueError as exc:
                errors.append(f"Default prize '{name}': {exc}")
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Append a prize. Raises ValueError on invalid input."""
        name = (name or "").strip()
        if not name:
            raise ValueError("prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("quantity must be a positive integer.")
        if self._find(name) is not None:
            raise ValueError(f"a prize named '{name}' already exists.")

        groups: list[str] = []
        for group in avoid_groups or []:
            cleaned = str(group).strip()
            if cleaned and cleaned not in groups:
                groups.append(cleaned)

        drawer = None
        if associated_drawer is not None and str(associated_drawer).strip():
            drawer = str(associated_drawer).strip()

        self._prizes.append(Prize(name=name, quantity=quantity,
                                  avoid_groups=groups, associated_drawer=drawer))

    def get_prizes(self):
        """Return prizes in current lottery order (a copy of the list)."""
        return list(self._prizes)

    def reorder_prizes(self, order):
        """Reorder prizes. order holds 1-based current positions in the new order.

        Returns True on success, False if order is not a permutation of 1..n.
        """
        n = len(self._prizes)
        try:
            is_valid = sorted(order) == list(range(1, n + 1))
        except TypeError:
            return False
        if not is_valid:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True

    def _find(self, name):
        for prize in self._prizes:
            if prize.name == name:
                return prize
        return None
