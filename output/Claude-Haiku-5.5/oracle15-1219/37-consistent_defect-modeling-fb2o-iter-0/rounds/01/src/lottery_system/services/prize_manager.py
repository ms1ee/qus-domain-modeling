"""Prize library management and round ordering."""

from lottery_system.models import Prize


DEFAULT_PRIZES = [
    # (name, quantity, level) in default addition order
    ("Third Prize - Movie Tickets", 5, 1),
    ("Second Prize - Shopping Cards", 3, 2),
    ("First Prize - 1 Day Annual Leave", 1, 3),
]


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Load the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, level in DEFAULT_PRIZES:
            if self._find(name) is not None:
                errors.append(f"Prize '{name}' already exists and was skipped")
                continue
            self._prizes.append(Prize(name, quantity, [], None, level=level))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None) -> Prize:
        """Append a custom prize to the end of the round sequence."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty")
        if quantity is None or int(quantity) < 1:
            raise ValueError("Prize quantity must be at least 1")
        if self._find(name) is not None:
            raise ValueError(f"Prize '{name}' already exists")
        prize = Prize(name, int(quantity), list(avoid_groups or []), associated_drawer, level=0)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current round order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order contains 1-based current positions in the new order."""
        count = len(self._prizes)
        try:
            normalized = [int(item) for item in order]
        except (TypeError, ValueError):
            return False
        if len(normalized) != count or sorted(normalized) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in normalized]
        return True

    def _find(self, name: str):
        for prize in self._prizes:
            if prize.name == name:
                return prize
        return None
