"""Prize library management and ordering."""

from lottery_system.constants import CHEN_QIXIAN, JIN_DUO, LI_BIN, MA_JIAQI
from lottery_system.models import Prize

DEFAULT_PRIZE_SPECS = [
    ("Third Prize - Movie Tickets", 6, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 4, [], JIN_DUO),
    ("Technology Department Exclusive Coupon", 3, ["Product Department"], MA_JIAQI),
    ("First Prize - 1 Day Annual Leave", 1, [], LI_BIN),
]


class PrizeManager:
    """Maintains the ordered list of prizes."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for name, quantity, avoid, drawer in DEFAULT_PRIZE_SPECS:
            try:
                self.add_prize(name, quantity, list(avoid), drawer)
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(p.name.casefold() == clean_name.casefold() for p in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")
        groups = [g.strip() for g in (avoid_groups or []) if g and g.strip()]
        drawer = None
        if associated_drawer and associated_drawer.strip():
            drawer = associated_drawer.strip()
        self._prizes.append(Prize(clean_name, quantity, groups, drawer))

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        n = len(self._prizes)
        if not all(isinstance(i, int) and not isinstance(i, bool) for i in order):
            return False
        if len(order) != n or sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in order]
        return True

    def set_avoid_groups(self, index: int, groups: list[str]) -> bool:
        """Set avoid groups of the prize at 1-based position ``index``."""
        if not 1 <= index <= len(self._prizes):
            return False
        cleaned = [g.strip() for g in groups if g and g.strip()]
        self._prizes[index - 1].avoid_groups = cleaned
        return True

    def remove_prize(self, index: int) -> bool:
        """Remove the prize at 1-based position ``index``."""
        if not 1 <= index <= len(self._prizes):
            return False
        del self._prizes[index - 1]
        return True
