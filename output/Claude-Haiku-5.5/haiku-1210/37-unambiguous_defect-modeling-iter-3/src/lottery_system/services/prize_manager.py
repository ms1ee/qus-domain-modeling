"""Prize library management."""

from lottery_system.default_data import DEFAULT_PRIZES
from lottery_system.models import Prize

ORDINAL_LEVELS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
    "sixth": 6,
    "seventh": 7,
    "eighth": 8,
    "ninth": 9,
    "tenth": 10,
}
UNRANKED_BASE_LEVEL = 100


class PrizeManager:
    """Keeps the ordered prize library. The list order is the lottery order."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            if self._find(name) is not None:
                errors.append(f"Prize Error: '{name}' already exists, skipped")
                continue
            self.add_prize(name, quantity, list(avoid_groups), drawer)
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None) -> Prize:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty")
        if self._find(clean_name) is not None:
            raise ValueError(f"Prize '{clean_name}' already exists")
        try:
            qty = int(quantity)
        except (TypeError, ValueError):
            raise ValueError("Quantity must be an integer")
        if qty < 1:
            raise ValueError("Quantity must be at least 1")
        groups = [group.strip() for group in (avoid_groups or []) if str(group).strip()]
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        prize = Prize(
            name=clean_name,
            quantity=qty,
            avoid_groups=groups,
            associated_drawer=drawer,
            level=self._infer_level(clean_name),
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """order holds 1-based current positions in the desired new order."""
        n = len(self._prizes)
        try:
            positions = [int(value) for value in order]
        except (TypeError, ValueError):
            return False
        if len(positions) != n or sorted(positions) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in positions]
        return True

    def _find(self, name: str) -> Prize | None:
        key = name.strip().lower()
        for prize in self._prizes:
            if prize.name.strip().lower() == key:
                return prize
        return None

    def _infer_level(self, name: str) -> int:
        first_word = name.split()[0].lower() if name.split() else ""
        if first_word in ORDINAL_LEVELS:
            return ORDINAL_LEVELS[first_word]
        return UNRANKED_BASE_LEVEL + len(self._prizes)
