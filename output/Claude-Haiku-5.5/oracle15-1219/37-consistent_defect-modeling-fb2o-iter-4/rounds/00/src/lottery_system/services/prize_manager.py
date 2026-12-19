"""Prize library management and prize ordering."""

from __future__ import annotations

from typing import Optional

from lottery_system.models import (
    DRAWER_CHEN_QIXIAN,
    DRAWER_JIN_DUO,
    DRAWER_MA_JIAQI,
    Prize,
)

# (name, quantity, avoid_groups, associated_drawer, level)
# level: higher value = higher prize rank
DEFAULT_PRIZE_SPECS = [
    ("Third Prize - Movie Tickets", 10, [], DRAWER_CHEN_QIXIAN, 1),
    ("Second Prize - Shopping Cards", 5, [], DRAWER_JIN_DUO, 2),
    ("First Prize - 1 Day Annual Leave", 2, [], DRAWER_MA_JIAQI, 3),
]


class PrizeManager:
    """Manages the prize library, avoidance groups and round order."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for name, quantity, avoid, drawer, level in DEFAULT_PRIZE_SPECS:
            if self._find(name) is not None:
                errors.append(f"Preset prize '{name}' already exists, skipped.")
                continue
            self._prizes.append(
                Prize(
                    name=name,
                    quantity=quantity,
                    avoid_groups=list(avoid),
                    associated_drawer=drawer,
                    level=level,
                    is_custom=False,
                )
            )
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None) -> Prize:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        if self._find(clean_name) is not None:
            raise ValueError(f"Prize '{clean_name}' already exists.")
        groups = [g.strip() for g in (avoid_groups or []) if g and g.strip()]
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=groups,
            associated_drawer=drawer,
            level=0,
            is_custom=True,
        )
        self._prizes.append(prize)
        return prize

    def set_avoid_groups(self, name: str, groups) -> bool:
        prize = self._find(name)
        if prize is None:
            return False
        prize.avoid_groups = [g.strip() for g in (groups or []) if g and g.strip()]
        return True

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """order: 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            valid = sorted(order) == list(range(1, n + 1))
        except TypeError:
            return False
        if not valid:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True

    def _find(self, name: str) -> Optional[Prize]:
        for prize in self._prizes:
            if prize.name == name:
                return prize
        return None
