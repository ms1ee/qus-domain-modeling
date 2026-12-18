"""Prize library management: presets, custom prizes, avoidance groups and ordering."""

from __future__ import annotations

from lottery_system.models import Prize, normalize

DEFAULT_PRIZES = (
    ("Third Prize - Movie Tickets", 3, "Chen Qixian"),
    ("Second Prize - Shopping Cards", 2, "Jin Duo"),
    ("First Prize - 1 Day Annual Leave", 1, "Ma Jiaqi"),
)


class PrizeManager:
    """Keeps the ordered list of prizes for the lottery rounds."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns error messages, if any."""
        errors: list[str] = []
        for name, quantity, drawer in DEFAULT_PRIZES:
            if any(normalize(p.name) == normalize(name) for p in self._prizes):
                continue
            try:
                self.add_prize(name, quantity, None, drawer)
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
        """Append a prize to the end of the current sequence."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("prize name must not be empty")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("quantity must be a positive integer")
        if any(normalize(p.name) == normalize(clean_name) for p in self._prizes):
            raise ValueError(f"a prize named '{clean_name}' already exists")
        drawer = associated_drawer.strip() if associated_drawer and associated_drawer.strip() else None
        prize = Prize(clean_name, quantity, self._clean_groups(avoid_groups), drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current round order."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        try:
            positions = list(order)
        except TypeError:
            return False
        if not all(isinstance(p, int) and not isinstance(p, bool) for p in positions):
            return False
        if sorted(positions) != list(range(1, len(self._prizes) + 1)):
            return False
        self._prizes = [self._prizes[p - 1] for p in positions]
        return True

    def set_avoid_groups(self, position: int, groups: list[str] | None) -> bool:
        """Set the avoidance groups of the prize at a 1-based position."""
        if not 1 <= position <= len(self._prizes):
            return False
        self._prizes[position - 1].avoid_groups = self._clean_groups(groups)
        return True

    @staticmethod
    def _clean_groups(groups: list[str] | None) -> list[str]:
        result: list[str] = []
        seen: set[str] = set()
        for group in groups or []:
            if not group or not str(group).strip():
                continue
            key = normalize(group)
            if key not in seen:
                seen.add(key)
                result.append(str(group).strip())
        return result
