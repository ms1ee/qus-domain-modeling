"""Prize library management."""

from lottery_system.config import DEFAULT_PRIZES
from lottery_system.models import Prize
from lottery_system.utils import norm


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for name, quantity, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, [], drawer)
            except ValueError as exc:
                errors.append(f"Preset prize '{name}' not added: {exc}")
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        clean_name = " ".join(str(name or "").split())
        if not clean_name:
            raise ValueError("prize name must not be empty")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("quantity must be a positive integer")
        if any(norm(p.name) == norm(clean_name) for p in self._prizes):
            raise ValueError(f"prize '{clean_name}' already exists")

        groups: list[str] = []
        for group in avoid_groups or []:
            cleaned = " ".join(str(group).split())
            if cleaned and norm(cleaned) not in {norm(g) for g in groups}:
                groups.append(cleaned)

        drawer = None
        if associated_drawer:
            drawer = " ".join(str(associated_drawer).split()) or None

        prize = Prize(clean_name, quantity, groups, drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` contains 1-based current positions in new order."""
        n = len(self._prizes)
        try:
            normalized = [int(x) for x in order]
        except (TypeError, ValueError):
            return False
        if sorted(normalized) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in normalized]
        return True
