"""Prize library management, avoidance groups and draw sequence."""
from __future__ import annotations

from lottery_system.models import Prize

# (name, quantity, associated lottery person)
PRESET_PRIZES: list[tuple[str, int, str]] = [
    ("Third Prize - Movie Tickets", 10, "Chen Qixian"),
    ("Second Prize - Shopping Cards", 5, "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 2, "Ma Jiaqi"),
]

_PRIZE_LEVEL_BY_WORD = {"first": 1, "second": 2, "third": 3}
_CUSTOM_LEVEL_BASE = 100


class PrizeManager:
    """Manages the prize library and the draw sequence. Starts with no prizes."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Load the preset prize library. Returns error messages (empty on success)."""
        errors: list[str] = []
        for name, quantity, drawer in PRESET_PRIZES:
            try:
                self._add(name, quantity, [], drawer, is_preset=True)
            except ValueError as exc:
                errors.append(f"Preset '{name}' not loaded: {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        """Add a custom prize at the end of the draw sequence.

        Raises ValueError for invalid name, quantity or duplicate names.
        """
        self._add(name, quantity, avoid_groups or [], associated_drawer, is_preset=False)

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current draw sequence (same Prize objects)."""
        return list(self._prizes)

    def update_avoid_groups(self, name: str, avoid_groups: list[str]) -> bool:
        """Replace the avoidance groups of the prize with the given name."""
        for prize in self._prizes:
            if prize.name.casefold() == name.strip().casefold():
                prize.avoid_groups = _clean_groups(avoid_groups)
                return True
        return False

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        count = len(self._prizes)
        if len(order) != count or sorted(order) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[index - 1] for index in order]
        for position, prize in enumerate(self._prizes, start=1):
            prize.sort_order = position
        return True

    def _add(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str],
        associated_drawer: str | None,
        is_preset: bool,
    ) -> Prize:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("prize name cannot be empty")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("quantity must be a positive integer")
        if any(p.name.casefold() == clean_name.casefold() for p in self._prizes):
            raise ValueError(f"prize '{clean_name}' already exists")
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=_clean_groups(avoid_groups),
            associated_drawer=drawer,
            level=self._compute_level(clean_name),
            sort_order=len(self._prizes) + 1,
            is_preset=is_preset,
        )
        self._prizes.append(prize)
        return prize

    def _compute_level(self, name: str) -> int:
        first_word = name.split()[0].casefold() if name.split() else ""
        if first_word in _PRIZE_LEVEL_BY_WORD:
            return _PRIZE_LEVEL_BY_WORD[first_word]
        return _CUSTOM_LEVEL_BASE + len(self._prizes)


def _clean_groups(groups: list[str] | None) -> list[str]:
    cleaned: list[str] = []
    for group in groups or []:
        text = group.strip() if group else ""
        if text and text not in cleaned:
            cleaned.append(text)
    return cleaned
