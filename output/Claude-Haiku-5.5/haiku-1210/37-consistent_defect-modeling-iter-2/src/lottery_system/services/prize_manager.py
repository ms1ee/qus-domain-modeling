"""Prize library management: presets, custom prizes, avoidance groups and sequencing."""
from __future__ import annotations

from lottery_system.data import DEFAULT_PRIZES
from lottery_system.models import Prize, normalize


class PrizeManager:
    """Maintains the ordered prize library. Starts empty."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, list(avoid_groups), drawer)
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None) -> None:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(normalize(p.name) == normalize(clean_name) for p in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")
        groups: list[str] = []
        for group in avoid_groups or []:
            cleaned = str(group).strip()
            if cleaned and cleaned not in groups:
                groups.append(cleaned)
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        self._prizes.append(Prize(clean_name, quantity, groups, drawer))

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def set_avoid_groups(self, prize_name: str, groups: list[str]) -> bool:
        for prize in self._prizes:
            if normalize(prize.name) == normalize(prize_name):
                cleaned: list[str] = []
                for group in groups or []:
                    text = str(group).strip()
                    if text and text not in cleaned:
                        cleaned.append(text)
                prize.avoid_groups = cleaned
                return True
        return False

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` contains 1-based current positions in the new order."""
        count = len(self._prizes)
        try:
            positions = list(order)
        except TypeError:
            return False
        if len(positions) != count:
            return False
        if not all(isinstance(p, int) and not isinstance(p, bool) for p in positions):
            return False
        if sorted(positions) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in positions]
        return True
