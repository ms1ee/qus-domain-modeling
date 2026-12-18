"""Order data model and input validation."""

import itertools

import config
import globalvar
from path_planner import to_cell_center

_ORDER_IDS = itertools.count(1)

ORDER_STATUSES = ("pending", "assigned", "picking_up", "delivering",
                  "completed")
_COORD_LABELS = ("restaurant x", "restaurant y", "customer x", "customer y")


def _now():
    """Return the current simulated tick."""
    return globalvar.get_value("tick") or 0


def validate_coordinates(values):
    """Validate the four order coordinates.

    Args:
        values: Sequence of four items, each an int or an integer string,
            in the order ``[restaurant_x, restaurant_y, customer_x,
            customer_y]``.

    Returns:
        list[int]: The four validated integers.

    Raises:
        ValueError: On wrong element count, non-integer input, or a value
            outside the 0-800 range.
    """
    values = list(values)
    if len(values) != 4:
        raise ValueError(
            "Expected exactly four coordinates: restaurant_x restaurant_y "
            "customer_x customer_y.")
    result = []
    for label, raw in zip(_COORD_LABELS, values):
        if isinstance(raw, bool):
            raise ValueError(f"{label} must be an integer, got '{raw}'.")
        if isinstance(raw, int):
            value = raw
        else:
            text = str(raw).strip()
            try:
                value = int(text)
            except ValueError:
                raise ValueError(
                    f"{label} must be an integer, got '{raw}'.") from None
        if not config.COORD_MIN <= value <= config.COORD_MAX:
            raise ValueError(
                f"{label} = {value} is outside the allowed range "
                f"{config.COORD_MIN}-{config.COORD_MAX}.")
        result.append(value)
    return result


class Order:
    """A delivery order from a restaurant to a customer.

    Input coordinates are converted to the centre of their grid cell.

    Attributes:
        id: Unique positive integer identifier.
        res_pos: Restaurant cell centre ``(x, y)``.
        cus_pos: Customer cell centre ``(x, y)``.
        status: One of ``ORDER_STATUSES``; ``"completed"`` after delivery.
        rider_id: ID of the assigned rider, or None.
        created_tick, assigned_tick, accepted_tick, picked_up_tick,
        completed_tick: Simulated times of lifecycle events.
        distance: Map units travelled by the rider for this order.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order; input positions are converted to cell centres.

        Args:
            res_pos: Raw restaurant coordinates ``(x, y)``.
            cus_pos: Raw customer coordinates ``(x, y)``.
        """
        self.id = next(_ORDER_IDS)
        self.res_pos = to_cell_center(*res_pos)
        self.cus_pos = to_cell_center(*cus_pos)
        self.status = "pending"
        self.rider_id = None
        self.created_tick = _now()
        self.assigned_tick = None
        self.accepted_tick = None
        self.picked_up_tick = None
        self.completed_tick = None
        self.distance = 0

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``.

        The caller is responsible for appending the order to
        ``rider.orders``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"
        self.assigned_tick = _now()

    def mark_accepted(self, tick):
        """Record that the rider started the pickup leg at ``tick``."""
        self.status = "picking_up"
        self.accepted_tick = tick

    def mark_picked_up(self, tick):
        """Record arrival at the restaurant and start of delivery."""
        self.status = "delivering"
        self.picked_up_tick = tick

    def mark_completed(self, tick):
        """Record delivery completion at ``tick``."""
        self.status = "completed"
        self.completed_tick = tick

    @property
    def time_taken(self):
        """Ticks from creation to completion, or None if not completed."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    @property
    def efficiency(self):
        """Distance travelled per tick (units/tick), or None."""
        taken = self.time_taken
        if not taken:
            return None
        return self.distance / taken

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "accepted_tick": self.accepted_tick,
            "picked_up_tick": self.picked_up_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
