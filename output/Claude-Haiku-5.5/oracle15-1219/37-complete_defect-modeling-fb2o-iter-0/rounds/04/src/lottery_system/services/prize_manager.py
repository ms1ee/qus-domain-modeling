"""Prize library management and lottery round ordering."""

from lottery_system.models import Prize


DEFAULT_PRIZES = [
    # (name, quantity, avoid_groups, associated lottery person)
    ("Third Prize - Movie Tickets", 5, [], "Li Bin"),
    ("Second Prize - Shopping Cards", 3, [], "Chen Qixian"),
    ("First Prize - 1 Day Annual Leave", 2, [], "Ma Jiaqi"),
]


class PrizeManager:
    """Keeps the ordered list of prizes for the lottery."""

    def __init__(self):
        self._prizes = []

    def load_default_prizes(self):
        """Load the preset prize library. Returns a list of error messages."""
        errors = []
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            if self.find_prize(name) is not None:
                errors.append(f"Prize already exists and was skipped: {name}")
                continue
            self.add_prize(name, quantity, list(avoid_groups), drawer)
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Append a prize to the end of the sequence and return it."""
        if not name or not str(name).strip():
            raise ValueError("Prize name must not be empty")
        if not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer")
        groups = []
        for group in avoid_groups or []:
            group = str(group).strip()
            if group and group not in groups:
                groups.append(group)
        drawer = associated_drawer.strip() if associated_drawer else None
        prize = Prize(str(name).strip(), quantity, groups, drawer or None)
        self._prizes.append(prize)
        return prize

    def get_prizes(self):
        """Return prizes in current lottery order (a new list, same objects)."""
        return list(self._prizes)

    def find_prize(self, name):
        for prize in self._prizes:
            if prize.name == name:
                return prize
        return None

    def reorder_prizes(self, order):
        """Reorder prizes.

        order: 1-based current positions in the desired new order,
        e.g. [3, 1, 2] means the third prize becomes first.
        Returns True on success, False if the order is not a permutation.
        """
        n = len(self._prizes)
        try:
            if len(order) != n or set(order) != set(range(1, n + 1)):
                return False
        except TypeError:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
