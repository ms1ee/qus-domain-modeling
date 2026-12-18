"""Order data model with coordinate conversion and lifecycle tracking."""

import math

import grid

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _validate_point(point, label):
    """Validate a raw (x, y) input point and return it as a tuple.

    Args:
        point: Sequence of two integers.
        label: Name used in error messages.

    Returns:
        tuple[int, int]: Validated point.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    if len(point) != 2:
        raise ValueError(f"{label} must have exactly two coordinates")
    x, y = point
    for name, value in (("x", x), ("y", y)):
        if not grid.is_valid_coord(value):
            raise ValueError(
                f"{label} {name}={value} is outside 0-{grid.MAP_SIZE}")
    return (x, y)


class Order:
    """A food delivery order from a restaurant to a customer."""

    _last_id = 0

    def __init__(self, res_pos, cus_pos, created_tick=0):
        """Create an order and convert coordinates to cell centres.

        Args:
            res_pos: Raw restaurant (x, y), each 0-800.
            cus_pos: Raw customer (x, y), each 0-800.
            created_tick: Simulated time of creation.

        Raises:
            ValueError: If a coordinate is invalid.
        """
        res_raw = _validate_point(res_pos, "restaurant")
        cus_raw = _validate_point(cus_pos, "customer")
        Order._last_id += 1
        self.id = Order._last_id
        self.res_input = res_raw
        self.cus_input = cus_raw
        self.res_pos = grid.to_cell_center(*res_raw)
        self.cus_pos = grid.to_cell_center(*cus_raw)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_tick = created_tick
        self.pickup_tick = None
        self.complete_tick = None
        dx = self.res_pos[0] - self.cus_pos[0]
        dy = self.res_pos[1] - self.cus_pos[1]
        self.distance = round(math.hypot(dx, dy), 2)

    def assign_to(self, rider_id):
        """Bind the order to a rider.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def mark_picking_up(self):
        """Mark that the assigned rider is heading to the restaurant."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self, tick):
        """Mark the food as picked up and in transit to the customer.

        Args:
            tick: Simulated time of pickup.
        """
        self.status = STATUS_DELIVERING
        self.pickup_tick = tick

    def complete(self, tick):
        """Mark the order as delivered.

        Args:
            tick: Simulated time of delivery.
        """
        self.status = STATUS_COMPLETED
        self.complete_tick = tick

    def time_taken(self):
        """Return ticks from creation to completion, or None if unfinished."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    def efficiency(self):
        """Return distance covered per tick, or None if unfinished."""
        taken = self.time_taken()
        if taken is None:
            return None
        return round(self.distance / max(taken, 1), 2)

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
        }
