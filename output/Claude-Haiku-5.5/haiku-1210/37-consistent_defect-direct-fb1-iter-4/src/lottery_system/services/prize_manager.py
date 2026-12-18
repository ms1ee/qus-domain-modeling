"""Prize library management, avoidance configuration and round ordering."""

from lottery_system.models import Prize

DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]


class PrizeManager:
    """Manages the ordered list of prizes. Starts with no prizes."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity)
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Append a prize to the end of the lottery sequence.

        Raises ValueError on invalid name, quantity or duplicate prize name.
        """
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if self._find_index(name) is not None:
            raise ValueError(f"Prize already exists: {name}")

        groups: list[str] = []
        for group in avoid_groups or []:
            group = str(group).strip()
            if group and group not in groups:
                groups.append(group)

        drawer = None
        if associated_drawer is not None and str(associated_drawer).strip():
            drawer = str(associated_drawer).strip()

        self._prizes.append(Prize(name, quantity, groups, drawer))

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery sequence."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order contains 1-based current positions in the new order."""
        n = len(self._prizes)
        if not isinstance(order, (list, tuple)) or len(order) != n:
            return False
        if any(isinstance(i, bool) or not isinstance(i, int) for i in order):
            return False
        if sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in order]
        return True

    def set_avoid_groups(self, index: int, groups: list[str]) -> None:
        """Set avoidance groups for the prize at 0-based index."""
        prize = self._prizes[index]
        cleaned: list[str] = []
        for group in groups:
            group = str(group).strip()
            if group and group not in cleaned:
                cleaned.append(group)
        prize.avoid_groups = cleaned

    def set_associated_drawer(self, index: int, drawer: str | None) -> None:
        """Set the associated lottery person for the prize at 0-based index."""
        prize = self._prizes[index]
        prize.associated_drawer = str(drawer).strip() if drawer and str(drawer).strip() else None

    def _find_index(self, name: str) -> int | None:
        for i, prize in enumerate(self._prizes):
            if prize.name == name:
                return i
        return None
