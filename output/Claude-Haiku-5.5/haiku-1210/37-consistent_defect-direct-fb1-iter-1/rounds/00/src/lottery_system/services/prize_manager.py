"""Prize library management, avoidance rule configuration and ordering."""

from __future__ import annotations

from dataclasses import replace

from lottery_system.models import Prize, normalize_group

# Preset prize library: (name, quantity), in default lottery order.
DEFAULT_PRIZES: list[tuple[str, int]] = [
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
]


def _clean_groups(avoid_groups: list[str] | str | None) -> list[str]:
    """Strip, drop empties and de-duplicate avoidance group names."""
    if avoid_groups is None:
        return []
    if isinstance(avoid_groups, str):
        avoid_groups = avoid_groups.split(",")
    cleaned: list[str] = []
    seen: set[str] = set()
    for group in avoid_groups:
        text = " ".join(str(group).split())
        if not text:
            continue
        key = normalize_group(text)
        if key not in seen:
            seen.add(key)
            cleaned.append(text)
    return cleaned


class PrizeManager:
    """Manages the ordered list of prizes for a lottery session."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prizes. Returns a list of error messages (empty on success)."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity)
            except ValueError as exc:
                errors.append(f"{name}: {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> None:
        """Append a prize to the end of the lottery sequence.

        Raises ValueError for an empty name, invalid quantity or duplicate name.
        """
        name = " ".join((name or "").split())
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Quantity must be a positive integer.")
        if self._find_index(name) is not None:
            raise ValueError(f"Prize '{name}' already exists.")
        drawer = (associated_drawer or "").strip() or None
        self._prizes.append(
            Prize(
                name=name,
                quantity=quantity,
                avoid_groups=_clean_groups(avoid_groups),
                associated_drawer=drawer,
            )
        )

    def update_prize_rules(
        self,
        position: int,
        avoid_groups: list[str] | str | None = None,
        associated_drawer: str | None = None,
    ) -> bool:
        """Set avoidance groups and lottery person of the prize at 1-based position."""
        if not 1 <= position <= len(self._prizes):
            return False
        prize = self._prizes[position - 1]
        prize.avoid_groups = _clean_groups(avoid_groups)
        prize.associated_drawer = (associated_drawer or "").strip() or None
        return True

    def get_prizes(self) -> list[Prize]:
        """Return a copy of the prize list in lottery order."""
        return [replace(p, avoid_groups=list(p.avoid_groups)) for p in self._prizes]

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. order holds 1-based current positions in the new order."""
        n = len(self._prizes)
        try:
            indexes = [int(x) for x in order]
        except (TypeError, ValueError):
            return False
        if len(indexes) != n or sorted(indexes) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in indexes]
        return True

    def _find_index(self, name: str) -> int | None:
        key = normalize_group(name)
        for index, prize in enumerate(self._prizes):
            if normalize_group(prize.name) == key:
                return index
        return None
