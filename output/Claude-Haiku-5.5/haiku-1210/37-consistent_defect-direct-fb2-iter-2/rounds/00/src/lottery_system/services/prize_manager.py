"""Prize library management, avoidance configuration and ordering."""

from lottery_system.models import Prize

DEFAULT_PRIZES: list[tuple[str, int]] = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns error messages for skipped entries."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            if self._find(name) is not None:
                errors.append(f"Prize '{name}' already exists, skipped")
                continue
            self._prizes.append(Prize(name=name, quantity=quantity))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        """Append a custom prize. Raises ValueError on invalid input."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty")
        if self._find(name) is not None:
            raise ValueError(f"Prize '{name}' already exists")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer")
        groups = [g.strip() for g in (avoid_groups or []) if g and g.strip()]
        drawer = associated_drawer.strip() if associated_drawer else None
        self._prizes.append(
            Prize(
                name=name,
                quantity=quantity,
                avoid_groups=groups,
                associated_drawer=drawer or None,
            )
        )

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery order (a shallow copy of the list)."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order.

        Returns True on success; False if `order` is not a permutation of all positions.
        """
        n = len(self._prizes)
        try:
            is_valid = sorted(order) == list(range(1, n + 1))
        except TypeError:
            return False
        if not is_valid:
            return False
        self._prizes = [self._prizes[pos - 1] for pos in order]
        return True

    def _find(self, name: str) -> Prize | None:
        for prize in self._prizes:
            if prize.name == name:
                return prize
        return None
