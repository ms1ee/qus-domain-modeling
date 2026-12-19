"""Prize library management: presets, custom prizes, avoidance groups and ordering."""

from __future__ import annotations

from lottery_system.models import Prize, normalize

DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Ma Jiaqi"),
]


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Load the preset prize library. Returns a list of messages for skipped items."""
        errors: list[str] = []
        existing = {normalize(p.name) for p in self._prizes}
        for name, quantity, avoid, drawer in DEFAULT_PRIZES:
            if normalize(name) in existing:
                errors.append(f"Prize already exists, skipped: {name}")
                continue
            self._prizes.append(Prize(name, quantity, list(avoid), drawer))
            existing.add(normalize(name))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None) -> Prize:
        """Add a custom prize at the end of the lottery sequence."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be an integer of at least 1.")
        if normalize(name) in {normalize(p.name) for p in self._prizes}:
            raise ValueError(f"A prize named '{name}' already exists.")
        groups = [g.strip() for g in (avoid_groups or []) if g and g.strip()]
        prize = Prize(name, quantity, groups, associated_drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery sequence."""
        return list(self._prizes)

    def set_avoid_groups(self, index: int, groups: list[str]) -> bool:
        """Set avoidance groups for the prize at 0-based index. Returns False if index is invalid."""
        if not 0 <= index < len(self._prizes):
            return False
        cleaned: list[str] = []
        for group in groups or []:
            group = group.strip()
            if group and group not in cleaned:
                cleaned.append(group)
        self._prizes[index].avoid_groups = cleaned
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            positions = [int(x) for x in order]
        except (TypeError, ValueError):
            return False
        if len(positions) != n or sorted(positions) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[pos - 1] for pos in positions]
        return True
