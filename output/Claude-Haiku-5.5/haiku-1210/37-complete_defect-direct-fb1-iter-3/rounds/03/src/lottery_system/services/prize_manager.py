"""Prize library management and ordering."""
from __future__ import annotations

from lottery_system.models import CHEN_QIXIAN, JIN_DUO, MA_JIAQI, Prize, normalize

DEFAULT_PRIZES: list[tuple[str, int, list[str], str | None]] = [
    ("Third Prize - Movie Tickets", 3, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 2, [], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, [], MA_JIAQI),
]


class PrizeManager:
    """Manages the prize list. Starts with no prizes."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Load preset prizes. Presets that are already loaded are skipped silently."""
        errors: list[str] = []
        existing = {normalize(p.name) for p in self._prizes}
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            if normalize(name) in existing:
                continue
            try:
                self.add_prize(name, quantity, avoid_groups, drawer)
            except ValueError as exc:
                errors.append(f"Cannot add preset prize '{name}': {exc}")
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
            raise ValueError("prize name cannot be empty")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("quantity must be a positive integer")
        key = normalize(name)
        if any(normalize(p.name) == key for p in self._prizes):
            raise ValueError(f"prize '{name}' already exists")
        drawer = associated_drawer.strip() if associated_drawer else None
        if drawer == "":
            drawer = None
        prize = Prize(
            name=name,
            quantity=quantity,
            avoid_groups=list(avoid_groups or []),
            associated_drawer=drawer,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """order holds 1-based current positions in the desired new sequence."""
        count = len(self._prizes)
        try:
            if sorted(order) != list(range(1, count + 1)):
                return False
        except TypeError:
            return False
        self._prizes = [self._prizes[position - 1] for position in order]
        return True
