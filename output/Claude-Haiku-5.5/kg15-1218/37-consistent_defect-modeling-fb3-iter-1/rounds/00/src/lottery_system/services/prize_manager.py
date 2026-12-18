"""Prize library management: presets, custom prizes, avoidance groups and ordering."""

from __future__ import annotations

from lottery_system.models import LI_BIN, JIN_DUO, CHEN_QIXIAN, Prize, normalize

DEFAULT_PRIZES = (
    ("Third Prize - Movie Tickets", 5, [], CHEN_QIXIAN),
    ("Second Prize - Shopping Cards", 3, ["Product Department"], JIN_DUO),
    ("First Prize - 1 Day Annual Leave", 1, [], LI_BIN),
)


class PrizeManager:
    """Maintains the ordered prize library. Starts with no prizes."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def load_default_prizes(self) -> list[str]:
        """Add the preset prizes. Returns a list of error messages (empty if none)."""
        errors: list[str] = []
        for name, quantity, avoid_groups, drawer in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity, list(avoid_groups), drawer)
            except ValueError as exc:
                errors.append(f"Preset prize '{name}' not loaded: {exc}")
        return errors

    def add_prize(
        self,
        name: str,
        quantity: int,
        avoid_groups: list[str] | None = None,
        associated_drawer: str | None = None,
    ) -> Prize:
        """Append a prize to the library. Raises ValueError on invalid input."""
        clean_name = (name or "").strip()
        if not clean_name:
            raise ValueError("prize name must not be empty")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("quantity must be a positive integer")
        if any(normalize(p.name) == normalize(clean_name) for p in self._prizes):
            raise ValueError(f"prize '{clean_name}' already exists")

        groups = _clean_groups(avoid_groups)
        drawer = (associated_drawer or "").strip() or None
        prize = Prize(
            name=clean_name,
            quantity=quantity,
            avoid_groups=groups,
            associated_drawer=drawer,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery order (a copy of the list)."""
        return list(self._prizes)

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        count = len(self._prizes)
        try:
            positions = [int(value) for value in order]
        except (TypeError, ValueError):
            return False
        if sorted(positions) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[pos - 1] for pos in positions]
        return True

    def update_avoid_groups(self, index: int, avoid_groups: list[str]) -> bool:
        """Set avoidance groups of the prize at 0-based index."""
        if not 0 <= index < len(self._prizes):
            return False
        self._prizes[index].avoid_groups = _clean_groups(avoid_groups)
        return True

    def remove_prize(self, index: int) -> bool:
        """Remove the prize at 0-based index."""
        if not 0 <= index < len(self._prizes):
            return False
        del self._prizes[index]
        return True


def _clean_groups(groups: list[str] | None) -> list[str]:
    cleaned: list[str] = []
    for group in groups or []:
        text = (group or "").strip()
        if text and normalize(text) not in {normalize(g) for g in cleaned}:
            cleaned.append(text)
    return cleaned
