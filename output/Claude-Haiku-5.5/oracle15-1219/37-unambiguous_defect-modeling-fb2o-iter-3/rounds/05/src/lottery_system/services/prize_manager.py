"""Prize library management, avoidance group configuration and sequencing."""

from __future__ import annotations

from lottery_system.models import Prize


DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 6, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Ma Jiaqi"),
]


def _clean_groups(groups: list[str] | None) -> list[str]:
    result: list[str] = []
    if not groups:
        return result
    for group in groups:
        text = str(group).strip()
        if text and text not in result:
            result.append(text)
    return result


def _is_int(value: object) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)


class PrizeManager:
    """Manages the ordered list of prizes. Starts with no prizes."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def _find_index(self, name: str) -> int | None:
        target = " ".join(name.split()).casefold()
        for index, prize in enumerate(self._prizes):
            if " ".join(prize.name.split()).casefold() == target:
                return index
        return None

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for name, quantity, avoid, drawer in DEFAULT_PRIZES:
            if self._find_index(name) is not None:
                errors.append(f"Prize already exists and was not added again: {name}")
                continue
            self._prizes.append(Prize(name, quantity, list(avoid), drawer))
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
        if not _is_int(quantity) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")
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

    def reorder_prizes(self, order: list[int]) -> bool:
        """order[i] is the 1-based current position of the prize that should
        occupy the (i+1)-th position in the new sequence."""
        count = len(self._prizes)
        if count == 0 or not isinstance(order, (list, tuple)):
            return False
        if len(order) != count or not all(_is_int(item) for item in order):
            return False
        if sorted(order) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True

    def set_avoid_groups(self, index: int, groups: list[str] | None) -> bool:
        if not 0 <= index < len(self._prizes):
            return False
        self._prizes[index].avoid_groups = _clean_groups(groups)
        return True

    def set_associated_drawer(self, index: int, drawer: str | None) -> bool:
        if not 0 <= index < len(self._prizes):
            return False
        self._prizes[index].associated_drawer = drawer or None
        return True
