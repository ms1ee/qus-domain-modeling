"""Prize library management: presets, custom prizes, avoidance and ordering."""

from lottery_system.models import Prize


# Preset prizes: (name, quantity, associated_drawer)
_DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, "Ma Jiaqi"),
]


def _infer_level(name):
    """Infer a numeric prize level from the prize name (higher = better)."""
    lowered = name.lower()
    if lowered.startswith("first prize"):
        return 3
    if lowered.startswith("second prize"):
        return 2
    if lowered.startswith("third prize"):
        return 1
    return 0


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    def __init__(self):
        self._prizes = []

    def load_default_prizes(self):
        """Add the preset prize library. Returns a list of error messages."""
        errors = []
        existing_names = {prize.name for prize in self._prizes}
        for name, quantity, drawer in _DEFAULT_PRIZES:
            if name in existing_names:
                errors.append(f"Prize already exists, skipped: {name}")
                continue
            self._prizes.append(
                Prize(
                    name=name,
                    quantity=quantity,
                    avoid_groups=[],
                    associated_drawer=drawer,
                    level=_infer_level(name),
                )
            )
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Append a custom prize at the end of the lottery sequence."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        prize = Prize(
            name=name,
            quantity=quantity,
            avoid_groups=list(avoid_groups) if avoid_groups else [],
            associated_drawer=associated_drawer or None,
            level=_infer_level(name),
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self):
        """Return prizes in current lottery sequence."""
        return list(self._prizes)

    def reorder_prizes(self, order):
        """Reorder prizes. `order` contains 1-based current positions in the new order.

        Returns True when the order is a valid permutation and was applied.
        """
        n = len(self._prizes)
        if not isinstance(order, list) or len(order) != n:
            return False
        if sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True

    def set_avoid_groups(self, index, groups):
        """Set avoidance groups for the prize at 1-based index. Returns success."""
        if not 1 <= index <= len(self._prizes):
            return False
        self._prizes[index - 1].avoid_groups = list(groups)
        return True

    def set_associated_drawer(self, index, drawer):
        """Set associated lottery person for the prize at 1-based index."""
        if not 1 <= index <= len(self._prizes):
            return False
        self._prizes[index - 1].associated_drawer = drawer or None
        return True
