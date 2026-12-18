"""Prize library management, avoidance rules and ordering."""

from lottery_system.models import Prize


DEFAULT_PRIZES = (
    ("Third Prize - Movie Tickets", 5),
    ("Second Prize - Shopping Cards", 3),
    ("First Prize - 1 Day Annual Leave", 1),
)


def _key(text: str) -> str:
    return (text or "").strip().casefold()


def _clean_groups(groups) -> list[str]:
    """Normalize avoid groups: strip, drop empties, remove duplicates."""
    if groups is None:
        return []
    if isinstance(groups, str):
        groups = groups.split(",")
    cleaned: list[str] = []
    seen: set[str] = set()
    for group in groups:
        text = str(group).strip()
        if not text or _key(text) in seen:
            continue
        seen.add(_key(text))
        cleaned.append(text)
    return cleaned


class PrizeManager:
    """Manages the prize list. Starts with no prizes."""

    def __init__(self) -> None:
        self._prizes: list[Prize] = []

    def _find_index(self, name: str) -> int | None:
        key = _key(name)
        for index, prize in enumerate(self._prizes):
            if _key(prize.name) == key:
                return index
        return None

    def load_default_prizes(self) -> list[str]:
        """Add the preset prize library. Returns a list of error messages."""
        errors: list[str] = []
        for name, quantity in DEFAULT_PRIZES:
            try:
                self.add_prize(name, quantity)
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
        """Add a prize to the end of the lottery order."""
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity < 1:
            raise ValueError("Prize quantity must be a positive integer.")
        if self._find_index(name) is not None:
            raise ValueError(f"Prize already exists: {name}")
        drawer = (associated_drawer or "").strip() or None
        prize = Prize(
            name=name,
            quantity=quantity,
            avoid_groups=_clean_groups(avoid_groups),
            associated_drawer=drawer,
        )
        self._prizes.append(prize)
        return prize

    def get_prizes(self) -> list[Prize]:
        """Return prizes in current lottery order."""
        return list(self._prizes)

    def set_avoid_groups(self, prize_name: str, groups) -> bool:
        """Replace the avoidance groups of an existing prize."""
        index = self._find_index(prize_name)
        if index is None:
            return False
        self._prizes[index].avoid_groups = _clean_groups(groups)
        return True

    def set_associated_drawer(self, prize_name: str, drawer: str | None) -> bool:
        """Set or clear the lottery person associated with an existing prize."""
        index = self._find_index(prize_name)
        if index is None:
            return False
        self._prizes[index].associated_drawer = (drawer or "").strip() or None
        return True

    def reorder_prizes(self, order: list[int]) -> bool:
        """Reorder prizes. `order` holds 1-based current positions in the new order."""
        count = len(self._prizes)
        try:
            values = [int(value) for value in order]
        except (TypeError, ValueError):
            return False
        if sorted(values) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in values]
        return True
