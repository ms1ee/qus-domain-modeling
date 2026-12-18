"""Prize library management and ordering."""

from lottery_system.config import DEFAULT_PRIZES
from lottery_system.models import Prize


class PrizeManager:
    """Manages the ordered list of prizes for a lottery session."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        existing = {p.name.casefold() for p in self._prizes}
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            if name.casefold() in existing:
                errors.append(f"Prize '{name}' already exists, skipped.")
                continue
            self.add_prize(name, quantity, avoid_groups, drawer)
            existing.add(name.casefold())
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        groups = [g.strip() for g in (avoid_groups or []) if g and g.strip()]
        drawer = associated_drawer.strip() if associated_drawer else None
        if not drawer:
            drawer = None
        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=list(dict.fromkeys(groups)),
            associated_drawer=drawer,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. ``order`` holds 1-based current positions in the new order."""
        try:
            order_list = [int(x) for x in order]
        except (TypeError, ValueError):
            return False
        n = len(self._prizes)
        if sorted(order_list) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in order_list]
        return True
