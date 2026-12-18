"""Prize library management, avoidance groups and ordering."""

from __future__ import annotations

from lottery_system.models import Prize


DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 5, [], "Chen Qixian"),
    ("Second Prize - Shopping Cards", 3, [], "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, [], "Ma Jiaqi"),
]

_LEVEL_BY_KEYWORD = {"first": 3, "second": 2, "third": 1}


def infer_level(name: str) -> int:
    """Derive a prize level from its leading keyword (First/Second/Third)."""
    words = name.strip().split(" ", 1)
    if not words or not words[0]:
        return 0
    return _LEVEL_BY_KEYWORD.get(words[0].casefold(), 0)


class PrizeManager:
    """Manages the ordered list of prizes for a lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self):
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, avoid_groups, drawer)
            except ValueError as exc:
                errors.append(f"{name}: {exc}")
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Append a prize to the end of the lottery sequence and return it."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("prize name must not be empty")
        if not isinstance(quantity, int) or quantity < 1:
            raise ValueError("prize quantity must be a positive integer")
        groups = self._clean_groups(avoid_groups)
        drawer = associated_drawer.strip() if associated_drawer else None
        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=groups,
            associated_drawer=drawer or None,
            level=infer_level(clean_name),
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self):
        """Return prizes in current lottery sequence."""
        return list(self._prizes)

    def set_avoid_groups(self, index: int, groups) -> bool:
        """Set avoidance groups for the prize at 0-based index."""
        if not 0 <= index < len(self._prizes):
            return False
        self._prizes[index].avoid_groups = self._clean_groups(groups)
        return True

    def set_associated_drawer(self, index: int, drawer) -> bool:
        """Set the lottery person for the prize at 0-based index."""
        if not 0 <= index < len(self._prizes):
            return False
        cleaned = drawer.strip() if drawer else ""
        self._prizes[index].associated_drawer = cleaned or None
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order contains 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            ints = [int(value) for value in order]
        except (TypeError, ValueError):
            return False
        if sorted(ints) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in ints]
        return True

    @staticmethod
    def _clean_groups(groups) -> list[str]:
        if not groups:
            return []
        cleaned: list[str] = []
        for group in groups:
            value = group.strip()
            if value and value not in cleaned:
                cleaned.append(value)
        return cleaned
