"""Prize library management and prize ordering."""

from __future__ import annotations

from lottery_system.config import DEFAULT_PRIZES
from lottery_system.models import (
    CUSTOM_PRIZE_LEVEL,
    Prize,
    normalize_text,
    parse_prize_level,
)

__all__ = ["PrizeManager", "sort_by_level", "parse_prize_level", "CUSTOM_PRIZE_LEVEL"]


def sort_by_level(prizes: list[Prize]) -> list[Prize]:
    """Return prizes sorted from highest level to lowest; ties keep their order."""
    return sorted(prizes, key=lambda prize: prize.level)


class PrizeManager:
    """Manages the prize library and the lottery round sequence."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, list(avoid_groups), drawer)
            except ValueError as exc:
                errors.append(f"Prize Error: '{name}': {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("prize name cannot be empty")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("quantity must be a positive integer")
        if any(normalize_text(p.name) == normalize_text(clean_name) for p in self._prizes):
            raise ValueError(f"prize '{clean_name}' already exists")

        groups: list[str] = []
        seen: set[str] = set()
        for group in avoid_groups or []:
            group = group.strip()
            key = normalize_text(group)
            if group and key not in seen:
                seen.add(key)
                groups.append(group)

        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        self._prizes.append(
            Prize(
                name=clean_name,
                quantity=quantity,
                avoid_groups=groups,
                associated_drawer=drawer,
                level=parse_prize_level(clean_name),
            )
        )

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery round order (a copy)."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order holds 1-based current positions in the new order."""
        count = len(self._prizes)
        try:
            values = [int(value) for value in order]
        except (TypeError, ValueError):
            return False
        if sorted(values) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in values]
        return True
