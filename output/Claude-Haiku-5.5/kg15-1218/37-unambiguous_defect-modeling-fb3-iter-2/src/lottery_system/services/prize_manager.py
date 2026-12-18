"""Prize library management: presets, custom prizes, and ordering."""

from lottery_system.models import Prize, normalize_text


DEFAULT_PRIZE_SPECS = [
    {
        "name": "Third Prize - Movie Tickets",
        "quantity": 5,
        "avoid_groups": [],
        "associated_drawer": "Chen Qixian",
    },
    {
        "name": "Second Prize - Shopping Cards",
        "quantity": 3,
        "avoid_groups": ["Product Department"],
        "associated_drawer": "Jin Duo",
    },
    {
        "name": "Technology Department Exclusive Coupon",
        "quantity": 2,
        "avoid_groups": ["Product Department"],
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
    """Manages the ordered prize library. Starts with no prizes."""

    def __init__(self):
        self._prizes = []

    def load_default_prizes(self):
        """Load the preset prize library.

        Returns a list of error messages (empty when everything loaded).
        """
        errors = []
        for spec in DEFAULT_PRIZE_SPECS:
            try:
                self.add_prize(
                    spec["name"],
                    spec["quantity"],
                    list(spec["avoid_groups"]),
                    spec["associated_drawer"],
                )
            except ValueError as exc:
                errors.append(str(exc))
        return errors

    def add_prize(self, name, quantity, avoid_groups=None, associated_drawer=None):
        """Append a prize to the end of the lottery sequence.

        Raises ValueError for invalid input. Returns the created Prize.
        """
        name = (name or "").strip()
        if not name:
            raise ValueError("Prize name cannot be empty.")
        if isinstance(quantity, bool) or not isinstance(quantity, int) or quantity <= 0:
            raise ValueError("Prize quantity must be a positive integer.")
        key = normalize_text(name)
        if any(normalize_text(prize.name) == key for prize in self._prizes):
            raise ValueError(f"Prize '{name}' already exists.")

        groups = []
        for group in avoid_groups or []:
            cleaned = str(group).strip()
            if cleaned and cleaned not in groups:
                groups.append(cleaned)

        drawer = None
        if associated_drawer is not None and str(associated_drawer).strip():
            drawer = str(associated_drawer).strip()

        prize = Prize(name=name, quantity=quantity, avoid_groups=groups,
                      associated_drawer=drawer)
        self._prizes.append(prize)
        return prize

    def get_prizes(self):
        """Return prizes in the current lottery order."""
        return list(self._prizes)

    def reorder_prizes(self, order):
        """Reorder prizes.

        order: 1-based current positions, listed in the new order.
        Returns True on success, False if order is not a permutation of 1..N.
        """
        count = len(self._prizes)
        try:
            normalized = [int(item) for item in order]
        except (TypeError, ValueError):
            return False
        if sorted(normalized) != list(range(1, count + 1)):
            return False
        self._prizes = [self._prizes[position - 1] for position in normalized]
        return True
