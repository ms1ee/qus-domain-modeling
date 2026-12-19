"""Prize library management, avoidance group configuration and ordering."""

from lottery_system.models import DRAWERS, Prize

DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 10),
    ("Second Prize - Shopping Cards", 5),
    ("First Prize - 1 Day Annual Leave", 2),
]


class PrizeManager:
    """Keeps the ordered list of prizes for the lottery."""

    def __init__(self):
        self._prizes = []

    def load_default_prizes(self):
        """Add the preset prize library. Returns a list of error messages."""
        errors = []
        for name, quantity in DEFAULT_PRIZES:
            if self._find(name) is not None:
                errors.append(f"Prize '{name}' already exists, skipped")
                continue
            self._prizes.append(Prize(name, quantity, [], None))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Add a custom prize at the end of the lottery sequence."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if self._find(name) is not None:
            raise ValueError(f"Prize '{name}' already exists.")
        if associated_drawer is not None and associated_drawer not in DRAWERS:
            raise ValueError(f"Unknown lottery person: '{associated_drawer}'.")
        groups = [group.strip() for group in (avoid_groups or []) if group and group.strip()]
        prize = Prize(name, quantity, groups, associated_drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self):
        """Return prizes in current lottery order."""
        return list(self._prizes)

    def set_avoid_groups(self, prize_name, groups):
        """Replace the avoidance groups of the named prize. Returns success flag."""
        prize = self._find(prize_name)
        if prize is None:
            return False
        prize.avoid_groups = [group.strip() for group in groups if group and group.strip()]
        return True

    def reorder_prizes(self, order):
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        n = len(self._prizes)
        if not isinstance(order, list):
            return False
        try:
            if sorted(order) != list(range(1, n + 1)):
                return False
        except TypeError:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True

    def _find(self, name):
        for prize in self._prizes:
            if prize.name == name:
                return prize
        return None
