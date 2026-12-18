"""Prize library management, avoidance rules and sequencing."""

from lottery_system.constants import CUSTOM_PRIZE_LEVEL, DEFAULT_PRIZES
from lottery_system.models import Prize
from lottery_system.utils import norm


class PrizeManager:
    """Manages the ordered list of prizes. Starts with no prizes."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, level in DEFAULT_PRIZES:
            if self.find_prize(name) is not None:
                errors.append(f"Prize already exists, skipped: {name}")
                continue
            self._prizes.append(
                Prize(
                    name=name,
                    quantity=quantity,
                    avoid_groups=[],
                    associated_drawer=None,
                    level=level,
                    is_preset=True,
                )
            )
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Add a custom prize at the end of the sequence."""
        name = (name or "").strip()
        if not name:
            raise ValueError("prize name cannot be empty")
        if not isinstance(quantity, int) or quantity < 1:
            raise ValueError("prize quantity must be a positive integer")
        if self.find_prize(name) is not None:
            raise ValueError(f"prize already exists: {name}")
        drawer = associated_drawer.strip() if associated_drawer else None
        self._prizes.append(
            Prize(
                name=name,
                quantity=quantity,
                avoid_groups=list(avoid_groups or []),
                associated_drawer=drawer or None,
                level=CUSTOM_PRIZE_LEVEL,
                is_preset=False,
            )
        )

    def get_prizes(self):
        """Return the prizes in current lottery sequence."""
        return list(self._prizes)

    def find_prize(self, name):
        """Return the prize with the given name (case-insensitive), or None."""
        key = norm(name)
        for prize in self._prizes:
            if norm(prize.name) == key:
                return prize
        return None

    def update_rules(self, name, avoid_groups=None, associated_drawer=None) -> bool:
        """Update avoidance groups and associated lottery person of a prize."""
        prize = self.find_prize(name)
        if prize is None:
            return False
        prize.avoid_groups = list(avoid_groups or [])
        drawer = associated_drawer.strip() if associated_drawer else None
        prize.associated_drawer = drawer or None
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order holds 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            ints = [int(v) for v in order]
        except (TypeError, ValueError):
            return False
        if sorted(ints) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in ints]
        return True
