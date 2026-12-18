"""Prize library management: presets, custom prizes, avoidance and ordering."""

from lottery_system.config import DEFAULT_PRIZES
from lottery_system.models import Prize, normalize_text


def _normalize_groups(groups) -> list[str]:
    """Clean group names: trim, collapse spaces, drop blanks and duplicates."""
    if not groups:
        return []
    if isinstance(groups, str):
        groups = [groups]
    result: list[str] = []
    seen: set[str] = set()
    for group in groups:
        cleaned = " ".join(str(group).split())
        if not cleaned:
            continue
        key = normalize_text(cleaned)
        if key in seen:
            continue
        seen.add(key)
        result.append(cleaned)
    return result


def _normalize_drawer(value):
    if value is None:
        return None
    cleaned = " ".join(str(value).split())
    return cleaned or None


class PrizeManager:
    """Manages the ordered prize library. Starts with no prizes."""

    def __init__(self):
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prizes. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, [], drawer)
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None) -> Prize:
        """Append a prize to the end of the lottery sequence."""
        cleaned_name = " ".join(str(name or "").split())
        if not cleaned_name:
            raise ValueError("Prize name cannot be empty.")
        if any(normalize_text(p.name) == normalize_text(cleaned_name) for p in self._prizes):
            raise ValueError(f"Prize '{cleaned_name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Quantity must be a positive integer.")
        prize = Prize(
            name=cleaned_name,
            quantity=quantity,
            avoid_groups=_normalize_groups(avoid_groups),
            associated_drawer=_normalize_drawer(associated_drawer),
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery order."""
        return list(self._prizes)

    def set_avoid_groups(self, position: int, groups) -> bool:
        """Set avoidance groups for the prize at 1-based position."""
        if not 1 <= position <= len(self._prizes):
            return False
        self._prizes[position - 1].avoid_groups = _normalize_groups(groups)
        return True

    def set_associated_drawer(self, position: int, drawer) -> bool:
        """Set the associated lottery person for the prize at 1-based position."""
        if not 1 <= position <= len(self._prizes):
            return False
        self._prizes[position - 1].associated_drawer = _normalize_drawer(drawer)
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order contains 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            normalized = [int(item) for item in order]
        except (TypeError, ValueError):
            return False
        if sorted(normalized) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[index - 1] for index in normalized]
        return True
