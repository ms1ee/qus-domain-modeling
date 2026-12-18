"""Prize library management."""

from lottery_system.models import Prize


PRESET_PRIZES = (
    ("Third Prize - Movie Tickets", 5, "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, "Ma Jiaqi"),
)


class PrizeManager:
    """Maintains the ordered list of prizes for the lottery."""

    def __init__(self):
        self._prizes = []

    def load_default_prizes(self):
        """Add the preset prize library. Returns a list of error/notice messages."""
        errors = []
        for name, quantity, drawer in PRESET_PRIZES:
            if any(prize.name == name for prize in self._prizes):
                errors.append(f"Prize '{name}' already exists, skipped.")
                continue
            self._prizes.append(Prize(name=name, quantity=quantity, avoid_groups=[],
                                      associated_drawer=drawer))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Append a custom prize. Raises ValueError on invalid input."""
        if name is None or not str(name).strip():
            raise ValueError("Prize name must not be empty.")
        name = str(name).strip()
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(prize.name == name for prize in self._prizes):
            raise ValueError(f"Prize '{name}' already exists.")
        groups = [g.strip() for g in (avoid_groups or []) if g and g.strip()]
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        prize = Prize(name=name, quantity=quantity, avoid_groups=groups,
                      associated_drawer=drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self):
        """Return prizes in current lottery sequence."""
        return list(self._prizes)

    def reorder_prizes(self, order):
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        if sorted(order) != list(range(1, len(self._prizes) + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True

    def set_avoid_groups(self, position, groups):
        """Set avoidance groups for the prize at 1-based position."""
        if not 1 <= position <= len(self._prizes):
            return False
        self._prizes[position - 1].avoid_groups = [
            g.strip() for g in groups if g and g.strip()
        ]
        return True

    def set_associated_drawer(self, position, drawer):
        """Set the lottery person of the prize at 1-based position (None clears it)."""
        if not 1 <= position <= len(self._prizes):
            return False
        cleaned = drawer.strip() if drawer and drawer.strip() else None
        self._prizes[position - 1].associated_drawer = cleaned
        return True
