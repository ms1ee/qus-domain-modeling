"""Prize library management, avoidance groups and ordering."""

from __future__ import annotations

from lottery_system.models import Prize

DEFAULT_PRIZES: list[dict] = [
    {
        "name": "Third Prize - Movie Tickets",
        "quantity": 5,
        "avoid_groups": [],
        "associated_drawer": "Chen Qixian",
    },
    {
        "name": "Technology Department Exclusive Coupon",
        "quantity": 3,
        "avoid_groups": ["Product Department"],
        "associated_drawer": "Jin Duo",
    },
    {
        "name": "Second Prize - Shopping Cards",
        "quantity": 2,
        "avoid_groups": ["Operations Department"],
        "associated_drawer": "Ma Jiaqi",
    },
    {
        "name": "First Prize - 1 Day Annual Leave",
        "quantity": 1,
        "avoid_groups": [],
        "associated_drawer": "Li Bin",
    },
]


class PrizeManager:
    """Manages the prize library. Starts with no prizes."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for spec in DEFAULT_PRIZES:
            try:
                self.add_prize(
                    spec["name"],
                    spec["quantity"],
                    list(spec["avoid_groups"]),
                    spec["associated_drawer"],
                )
            except ValueError as exc:
                errors.append(f"{spec['name']}: {exc}")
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
        if any(prize.name == name for prize in self._prizes):
            raise ValueError(f"Prize '{name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        drawer = associated_drawer.strip() if associated_drawer else None
        prize = Prize(
            name=name,
            quantity=quantity,
            avoid_groups=[g for g in (avoid_groups or []) if g],
            associated_drawer=drawer or None,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def set_avoid_groups(self, position: int, groups: list[str]) -> bool:
        """Set avoidance groups of the prize at a 1-based position."""
        if not 1 <= position <= len(self._prizes):
            return False
        unique = list(dict.fromkeys(g for g in groups if g))
        self._prizes[position - 1].avoid_groups = unique
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """order holds 1-based current positions in the new order."""
        count = len(self._prizes)
        if sorted(order) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[index - 1] for index in order]
        return True
