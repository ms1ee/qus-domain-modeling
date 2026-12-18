"""Prize library management, avoidance group configuration and ordering."""

from __future__ import annotations

from lottery_system.default_data import DEFAULT_PRIZES
from lottery_system.models import Prize, normalize


def _clean_groups(groups: list[str] | None) -> list[str]:
    cleaned: list[str] = []
    seen: set[str] = set()
    for group in groups or []:
        text = " ".join(str(group).split())
        key = normalize(text)
        if text and key not in seen:
            seen.add(key)
            cleaned.append(text)
    return cleaned


class PrizeManager:
    """Manages the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Prizes whose names already exist are skipped.

        Returns a list of messages describing skipped entries (empty if all added).
        """
        errors: list[str] = []
        existing = {normalize(p.name) for p in self._prizes}
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            if normalize(name) in existing:
                errors.append(f"Skipped default prize already present: '{name}'")
                continue
            self.add_prize(name, quantity, list(avoid_groups), drawer)
            existing.add(normalize(name))
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        name_text = " ".join(str(name).split())
        if not name_text:
            raise ValueError("prize name must not be empty")
        if not isinstance(quantity, int) or isinstance(quantity, bool) or quantity <= 0:
            raise ValueError("quantity must be a positive integer")
        if any(normalize(p.name) == normalize(name_text) for p in self._prizes):
            raise ValueError(f"prize '{name_text}' already exists")
        drawer = None
        if associated_drawer is not None and str(associated_drawer).strip():
            drawer = " ".join(str(associated_drawer).split())
        self._prizes.append(
            Prize(
                name=name_text,
                quantity=quantity,
                avoid_groups=_clean_groups(avoid_groups),
                associated_drawer=drawer,
            )
        )

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def set_avoid_groups(self, position: int, groups: list[str]) -> bool:
        """Set avoidance groups for the prize at 1-based position."""
        if not 1 <= position <= len(self._prizes):
            return False
        self._prizes[position - 1].avoid_groups = _clean_groups(groups)
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` lists 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            if len(order) != n or sorted(order) != list(range(1, n + 1)):
                return False
        except TypeError:
            return False
        self._prizes = [self._prizes[i - 1] for i in order]
        return True
