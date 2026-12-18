"""Prize library management, avoidance rules and ordering."""

from lottery_system.constants import DEFAULT_PRIZES
from lottery_system.models import Prize


class PrizeManager:
    """Manages the ordered list of prizes. Starts with no prizes."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            if self._find_index(name) is not None:
                errors.append(f"Prize already exists and was not added again: {name}")
                continue
            self._prizes.append(Prize(name, quantity))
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
        if not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if self._find_index(clean_name) is not None:
            raise ValueError(f"Prize already exists: {clean_name}")
        drawer = associated_drawer.strip() if associated_drawer else None
        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=_clean_groups(avoid_groups),
            associated_drawer=drawer or None,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def set_avoid_groups(self, prize_name: str, groups: list[str]) -> bool:
        index = self._find_index(prize_name)
        if index is None:
            return False
        self._prizes[index].avoid_groups = _clean_groups(groups)
        return True

    def set_associated_drawer(self, prize_name: str, drawer: str | None) -> bool:
        index = self._find_index(prize_name)
        if index is None:
            return False
        cleaned = drawer.strip() if drawer else None
        self._prizes[index].associated_drawer = cleaned or None
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """order[k] is the 1-based current position of the prize that should become k-th."""
        count = len(self._prizes)
        if sorted(order) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True

    def _find_index(self, name: str) -> int | None:
        for index, prize in enumerate(self._prizes):
            if prize.name == name:
                return index
        return None


def _clean_groups(groups: list[str] | None) -> list[str]:
    cleaned: list[str] = []
    for group in groups or []:
        value = group.strip()
        if value and value not in cleaned:
            cleaned.append(value)
    return cleaned
