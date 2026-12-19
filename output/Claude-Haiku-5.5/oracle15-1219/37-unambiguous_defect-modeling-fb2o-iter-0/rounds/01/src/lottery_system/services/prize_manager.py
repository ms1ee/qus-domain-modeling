"""Prize library management and ordering."""

from __future__ import annotations

from typing import Optional

from lottery_system.models import Prize, normalize_text, LI_BIN, CHEN_QIXIAN, JIN_DUO, MA_JIAQI

# Preset prize library: (name, quantity, associated lottery person)
PRESET_PRIZES: list[tuple[str, int, Optional[str]]] = [
    ("Third Prize - Movie Tickets", 5, CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, MA_JIAQI),
]


class PrizeManager:
    """Manages the ordered list of prizes for a lottery session."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prizes. Returns error messages for skipped presets."""
        errors: list[str] = []
        for name, quantity, drawer in PRESET_PRIZES:
            try:
                self.add_prize(name, quantity, None, drawer)
            except ValueError as exc:
                errors.append(f"Preset prize skipped: {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: Optional[list[str]] = None,
        associated_drawer: Optional[str] = None,
    ) -> Prize:
        """Append a new prize to the end of the lottery sequence."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        key = normalize_text(clean_name)
        if any(normalize_text(p.name) == key for p in self._prizes):
            raise ValueError(f"Prize already exists: {clean_name}")
        drawer = (associated_drawer or "").strip() or None
        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=list(avoid_groups or []),
            associated_drawer=drawer,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return the prizes in current lottery order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        n = len(self._prizes)
        if len(order) != n:
            return False
        if sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[pos - 1] for pos in order]
        return True
