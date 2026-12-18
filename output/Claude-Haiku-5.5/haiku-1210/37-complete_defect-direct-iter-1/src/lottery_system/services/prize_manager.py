"""Prize library management and ordering."""

from lottery_system.constants import normalize
from lottery_system.default_data import DEFAULT_PRIZES
from lottery_system.models import Prize


class PrizeManager:
    """Manages the ordered prize list."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add preset prizes. Prizes whose names already exist are skipped and reported."""
        errors: list[str] = []
        existing = {normalize(p.name) for p in self._prizes}
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            if normalize(name) in existing:
                errors.append(f"Prize already exists, skipped: {name}")
                continue
            self.add_prize(name, quantity, list(avoid_groups), drawer)
            existing.add(normalize(name))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        groups = [g.strip() for g in (avoid_groups or []) if g and g.strip()]
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        self._prizes.append(Prize(name, quantity, groups, drawer))

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """order: 1-based current positions, listed in the new desired order."""
        n = len(self._prizes)
        try:
            ints = [int(x) for x in order]
        except (TypeError, ValueError):
            return False
        if sorted(ints) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in ints]
        return True
