"""Prize library management: presets, custom prizes, avoidance groups, ordering."""
from __future__ import annotations

from lottery_system.models import CHEN_QIXIAN, JIN_DUO, MA_JIAQI, Prize, same_text

PRESET_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, [], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, [], MA_JIAQI),
]


class PrizeManager:
    """Holds the ordered list of prizes for the lottery."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, avoid_groups, drawer in PRESET_PRIZES:
            if self._find_index(name) is not None:
                errors.append(f"Prize already exists: {name}")
                continue
            self._prizes.append(Prize(name, quantity, list(avoid_groups), drawer))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None) -> Prize:
        """Append a custom prize. Raises ValueError on invalid input."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")
        if self._find_index(clean_name) is not None:
            raise ValueError(f"A prize named '{clean_name}' already exists.")
        groups = [g.strip() for g in (avoid_groups or []) if g and g.strip()]
        drawer = associated_drawer.strip() if associated_drawer else None
        drawer = drawer or None
        prize = Prize(clean_name, quantity, groups, drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order contains 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            positions = [int(p) for p in order]
        except (TypeError, ValueError):
            return False
        if sorted(positions) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[p - 1] for p in positions]
        return True

    def set_avoid_groups(self, index: int, groups: list[str]) -> bool:
        """Set avoidance groups for the prize at 1-based index."""
        if not self._valid_index(index):
            return False
        self._prizes[index - 1].avoid_groups = [g.strip() for g in groups if g and g.strip()]
        return True

    def set_associated_drawer(self, index: int, drawer: str | None) -> bool:
        """Set the associated lottery person for the prize at 1-based index."""
        if not self._valid_index(index):
            return False
        clean = drawer.strip() if drawer else None
        self._prizes[index - 1].associated_drawer = clean or None
        return True

    def _valid_index(self, index) -> bool:
        return isinstance(index, int) and 1 <= index <= len(self._prizes)

    def _find_index(self, name: str):
        key = same_text(name)
        for i, prize in enumerate(self._prizes):
            if same_text(prize.name) == key:
                return i
        return None
