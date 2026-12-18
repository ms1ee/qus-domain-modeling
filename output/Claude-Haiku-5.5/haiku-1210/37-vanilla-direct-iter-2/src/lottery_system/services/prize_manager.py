"""Prize library management, avoidance rules and ordering."""

from __future__ import annotations

from lottery_system.models import CHEN_QIXIAN, JIN_DUO, MA_JIAQI, Prize

DEFAULT_PRIZES = [
    ("Third Prize - Movie Tickets", 5, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, [], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, [], MA_JIAQI),
]


def _clean_groups(groups: list[str] | None) -> list[str]:
    if not groups:
        return []
    cleaned: list[str] = []
    for group in groups:
        group = group.strip()
        if group and group.casefold() not in {g.casefold() for g in cleaned}:
            cleaned.append(group)
    return cleaned


def _clean_drawer(drawer: str | None) -> str | None:
    if drawer is None:
        return None
    drawer = drawer.strip()
    return drawer or None


class PrizeManager:
    """Manages the ordered prize list."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for name, quantity, avoid, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, avoid, drawer)
            except ValueError as exc:
                errors.append(str(exc))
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
            raise ValueError("Prize name cannot be empty.")
        if any(p.name.casefold() == name.casefold() for p in self._prizes):
            raise ValueError(f"Prize '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        prize = Prize(
            name=name,
            quantity=quantity,
            avoid_groups=_clean_groups(avoid_groups),
            associated_drawer=_clean_drawer(associated_drawer),
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def update_rules(
        self,
        name: str,
        avoid_groups: list[str] | None,
        associated_drawer: str | None,
    ) -> Prize:
        """Replace avoidance groups and associated lottery person of a prize."""
        for prize in self._prizes:
            if prize.name.casefold() == name.strip().casefold():
                prize.avoid_groups = _clean_groups(avoid_groups)
                prize.associated_drawer = _clean_drawer(associated_drawer)
                return prize
        raise ValueError(f"Prize '{name}' not found.")

    def reorder_prizes(self, order: list[int]) -> bool:
        """order holds 1-based current positions in the desired new sequence."""
        n = len(self._prizes)
        if not isinstance(order, list) or len(order) != n:
            return False
        if any(isinstance(i, bool) or not isinstance(i, int) for i in order):
            return False
        if sorted(order) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[i - 1] for i in order]
        return True
