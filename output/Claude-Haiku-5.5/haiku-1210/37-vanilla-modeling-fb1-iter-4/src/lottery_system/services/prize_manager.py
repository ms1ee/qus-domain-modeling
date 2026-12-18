"""Prize library management."""

from __future__ import annotations

from lottery_system.models import CHEN_QIXIAN, JIN_DUO, LOTTERY_PERSONS, MA_JIAQI, Prize

DEFAULT_PRIZES = (
    ("Third Prize - Movie Tickets", 5, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, [], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, [], MA_JIAQI),
)


class PrizeManager:
    """Keeps the ordered list of prizes for the lottery."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        errors: list[str] = []
        for name, quantity, avoid, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, list(avoid), drawer)
            except ValueError as exc:
                errors.append(f"{name}: {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("Prize name must not be empty.")
        if any(p.name.casefold() == clean_name.casefold() for p in self._prizes):
            raise ValueError(f"Prize '{clean_name}' already exists.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Quantity must be a positive integer.")

        groups: list[str] = []
        for group in avoid_groups or []:
            cleaned = str(group).strip()
            if cleaned and cleaned not in groups:
                groups.append(cleaned)

        drawer = (associated_drawer or "").strip() or None
        if drawer is not None and drawer not in LOTTERY_PERSONS:
            raise ValueError(
                f"Unknown lottery person '{drawer}'. "
                f"Choose from: {', '.join(LOTTERY_PERSONS)}."
            )

        prize = Prize(clean_name, quantity, groups, drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """`order` lists 1-based current positions in the desired new sequence."""
        try:
            positions = [int(x) for x in order]
        except (TypeError, ValueError):
            return False
        n = len(self._prizes)
        if sorted(positions) != list(range(1, n + 1)):
            return False
        self._prizes = [self._prizes[p - 1] for p in positions]
        return True
