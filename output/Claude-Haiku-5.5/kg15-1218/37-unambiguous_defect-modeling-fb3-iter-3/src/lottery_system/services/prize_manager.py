"""Prize library management: presets, custom prizes, avoidance groups and ordering."""

from lottery_system.defaults import DEFAULT_PRIZES
from lottery_system.models import Prize, normalize


class PrizeManager:
    """Maintains the ordered list of prizes for the lottery process."""

    def __init__(self):
        self._prizes = []

    def load_default_prizes(self):
        """Add the preset prize library. Returns a list of error messages."""
        errors = []
        for name, quantity, avoid_groups, drawer, level in DEFAULT_PRIZES:
            try:
                prize = self.add_prize(name, quantity, avoid_groups, drawer)
                prize.level = level
            except ValueError as exc:
                errors.append(f"Prize Error for '{name}': {exc}")
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Add a prize at the end of the current sequence. Returns the created Prize.

        Raises ValueError if the input is invalid.
        """
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(normalize(existing.name) == normalize(name) for existing in self._prizes):
            raise ValueError(f"Prize '{name}' already exists.")

        groups = []
        for group in avoid_groups or []:
            group = str(group).strip()
            if group and group not in groups:
                groups.append(group)

        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None

        # Level is derived from the prize name inside Prize (First/Second/Third), default otherwise.
        prize = Prize(name, quantity, groups, drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self):
        """Return the prizes in current lottery sequence."""
        return list(self._prizes)

    def reorder_prizes(self, order):
        """Reorder prizes. `order` holds 1-based current positions in the new order.

        Returns True on success, False if `order` is not a full permutation.
        """
        n = len(self._prizes)
        try:
            positions = [int(item) for item in order]
        except (TypeError, ValueError):
            return False
        if sorted(positions) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in positions]
        return True
