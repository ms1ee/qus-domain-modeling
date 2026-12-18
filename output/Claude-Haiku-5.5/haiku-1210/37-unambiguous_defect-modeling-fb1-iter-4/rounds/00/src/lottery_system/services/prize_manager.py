"""Prize library management."""

import re

from lottery_system.config import PRESET_PRIZES
from lottery_system.models import Prize

_LEVEL_WORDS = {
    "first": 1,
    "second": 2,
    "third": 3,
    "fourth": 4,
    "fifth": 5,
}
_LEVEL_PATTERN = re.compile(r"^\s*(first|second|third|fourth|fifth)\s+prize\b", re.IGNORECASE)


def _infer_level(name: str) -> int:
    match = _LEVEL_PATTERN.match(name)
    if match:
        return _LEVEL_WORDS[match.group(1).lower()]
    return 99


class PrizeManager:
    """Manages the ordered prize list. Starts empty."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for preset in PRESET_PRIZES:
            if self._find(preset["name"]) is not None:
                errors.append(f"Preset prize already exists: {preset['name']}")
                continue
            prize = Prize(
                name=preset["name"],
                quantity=preset["quantity"],
                avoid_groups=list(preset["avoid_groups"]),
                associated_drawer=preset["associated_drawer"],
                level=preset["level"],
                is_preset=True,
            )
            self._append(prize)
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name must not be empty.")
        if not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        if self._find(name) is not None:
            raise ValueError(f"Prize already exists: {name}")
        drawer = associated_drawer.strip() if associated_drawer else None
        prize = Prize(
            name=name,
            quantity=quantity,
            avoid_groups=list(avoid_groups or []),
            associated_drawer=drawer or None,
            level=_infer_level(name),
            is_preset=False,
        )
        self._append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. ``order`` holds 1-based current positions in the new order."""
        total = len(self._prizes)
        try:
            normalized = [int(item) for item in order]
        except (TypeError, ValueError):
            return False
        if sorted(normalized) != list(range(1, total + 1)):
            return False
        self._prizes = [self._prizes[index - 1] for index in normalized]
        for position, prize in enumerate(self._prizes, start=1):
            prize.sequence_number = position
        return True

    def _append(self, prize: Prize) -> None:
        prize.sequence_number = len(self._prizes) + 1
        self._prizes.append(prize)

    def _find(self, name: str) -> Prize | None:
        target = name.strip().casefold()
        for prize in self._prizes:
            if prize.name.strip().casefold() == target:
                return prize
        return None
