"""Prize library management: presets, custom prizes, avoidance groups and ordering."""

from __future__ import annotations

from lottery_system.models import CHEN_QIXIAN, JIN_DUO, MA_JIAQI, Prize, normalize


class PrizeManager:
    """Maintains the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        defaults = [
            ("Third Prize - Movie Tickets", 5, [], JIN_DUO),
            ("Second Prize - Shopping Cards", 3, [], CHEN_QIXIAN),
            ("First Prize - 1 Day Annual Leave", 1, [], MA_JIAQI),
        ]
        for name, quantity, avoid_groups, drawer in defaults:
            if self._find_index(name) is not None:
                errors.append(f"Prize '{name}' already exists and was not added")
                continue
            self._prizes.append(Prize(name, quantity, list(avoid_groups), drawer))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        """Add a custom prize at the end of the lottery sequence."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer")
        if self._find_index(clean_name) is not None:
            raise ValueError(f"Prize '{clean_name}' already exists")
        groups = self._clean_groups(avoid_groups)
        drawer = (associated_drawer or "").strip() or None
        prize = Prize(clean_name, quantity, groups, drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery order."""
        return list(self._prizes)

    def set_avoid_groups(self, index: int, avoid_groups: list[str] | None) -> bool:
        """Set avoidance groups for the prize at 0-based index."""
        if index < 0 or index >= len(self._prizes):
            return False
        self._prizes[index].avoid_groups = self._clean_groups(avoid_groups)
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        count = len(self._prizes)
        if sorted(order) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True

    @staticmethod
    def _clean_groups(groups: list[str] | None) -> list[str]:
        cleaned: list[str] = []
        for group in groups or []:
            text = (group or "").strip()
            if text and text not in cleaned:
                cleaned.append(text)
        return cleaned

    def _find_index(self, name: str) -> int | None:
        target = normalize(name)
        for index, prize in enumerate(self._prizes):
            if normalize(prize.name) == target:
                return index
        return None
