"""Prize library management: presets, custom prizes, avoidance groups and ordering."""
from __future__ import annotations

from typing import Optional

from lottery_system.constants import CHEN_QIXIAN, JIN_DUO, MA_JIAQI
from lottery_system.models import Prize

PRESET_PRIZES = (
    {
        "name": "Third Prize - Movie Tickets",
        "quantity": 5,
        "level": 3,
        "drawer": CHEN_QIXIAN,
    },
    {
        "name": "Second Prize - Shopping Cards",
        "quantity": 3,
        "level": 2,
        "drawer": JIN_DUO,
    },
    {
        "name": "First Prize - 1 Day Annual Leave",
        "quantity": 1,
        "level": 1,
        "drawer": MA_JIAQI,
    },
)


class PrizeManager:
    """Manages the ordered list of prizes for a lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of errors (empty on success)."""
        errors: list[str] = []
        existing = {prize.name for prize in self._prizes}
        for preset in PRESET_PRIZES:
            if preset["name"] in existing:
                continue
            self._prizes.append(
                Prize(
                    name=preset["name"],
                    quantity=preset["quantity"],
                    avoid_groups=[],
                    associated_drawer=preset["drawer"],
                    level=preset["level"],
                    is_preset=True,
                )
            )
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: Optional[list[str]] = None,
        associated_drawer: Optional[str] = None,
    ) -> Prize:
        """Add a custom prize at the end of the lottery sequence."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        if any(prize.name == clean_name for prize in self._prizes):
            raise ValueError(f"A prize named '{clean_name}' already exists.")

        groups = [group.strip() for group in (avoid_groups or []) if group and group.strip()]
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=groups,
            associated_drawer=drawer,
            level=None,
            is_preset=False,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in the current lottery sequence."""
        return list(self._prizes)

    def set_avoid_groups(self, index: int, groups: list[str]) -> bool:
        """Set avoidance groups for the prize at 0-based index."""
        if not 0 <= index < len(self._prizes):
            return False
        cleaned = [group.strip() for group in groups if group and group.strip()]
        self._prizes[index].avoid_groups = cleaned
        return True

    def set_associated_drawer(self, index: int, drawer: Optional[str]) -> bool:
        """Set the associated lottery person for the prize at 0-based index."""
        if not 0 <= index < len(self._prizes):
            return False
        self._prizes[index].associated_drawer = drawer.strip() if drawer and drawer.strip() else None
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order contains 1-based current positions in the new order."""
        count = len(self._prizes)
        if not isinstance(order, list) or len(order) != count:
            return False
        if not all(isinstance(item, int) and not isinstance(item, bool) for item in order):
            return False
        if sorted(order) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
