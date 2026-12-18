"""Order data model.

An order is described by the restaurant and customer locations entered by the
user, given as ``[x, y]`` pairs in the range 0-800. Locations are converted to
grid cell centres for routing.
"""

import itertools

import config
import globalvar
from path_planner import PathPlanner

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def validate_point(point):
    """Validate an ``[x, y]`` location and return it as a tuple of ints.

    Args:
        point: Sequence of two integers in the range 0..map_size.

    Returns:
        Tuple ``(x, y)``.

    Raises:
        ValueError: If the point has the wrong shape, type, or range.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError("A location must consist of exactly two coordinates [x, y].")
    size = config.SETTINGS["map_size"]
    values = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Coordinate {value!r} is not an integer.")
        if not 0 <= value <= size:
            raise ValueError(f"Coordinate {value} is outside the range 0-{size}.")
        values.append(value)
    return values[0], values[1]


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        res_pos: Restaurant location as entered ``(x, y)``.
        cus_pos: Customer location as entered ``(x, y)``.
        res_center: Restaurant grid-cell centre ``(x, y)``.
        cus_center: Customer grid-cell centre ``(x, y)``.
        status: One of the ``STATUS_*`` constants.
        rider_id: ID of the assigned rider, or None.
        start_tick: Simulated tick when the order was created.
        pickup_tick: Tick when the rider reached the restaurant.
        complete_tick: Tick when the order was delivered.
        distance: Street distance between restaurant and customer centres.
    """

    def __init__(self, res_pos, cus_pos):
        """Create a pending order.

        Args:
            res_pos: Restaurant location ``[x, y]`` (0-800).
            cus_pos: Customer location ``[x, y]`` (0-800).

        Raises:
            ValueError: If either location is invalid.
        """
        self.id = next(_ORDER_IDS)
        self.res_pos = validate_point(res_pos)
        self.cus_pos = validate_point(cus_pos)
        self.res_center = PathPlanner.grid_center(*self.res_pos)
        self.cus_center = PathPlanner.grid_center(*self.cus_pos)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_tick = globalvar.get_value("tick", 0)
        self.pickup_tick = None
        self.complete_tick = None
        self.distance = PathPlanner.manhattan(self.res_center, self.cus_center)

    def assign_to(self, rider_id):
        """Record the rider this order is assigned to.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        if self.status == STATUS_PENDING:
            self.status = STATUS_ASSIGNED

    def start_pickup(self):
        """Mark that the assigned rider has started towards the restaurant."""
        self.status = STATUS_PICKING_UP

    def mark_picked_up(self, tick):
        """Record arrival at the restaurant and start delivery.

        Args:
            tick: Simulated tick of the pickup.
        """
        self.pickup_tick = tick
        self.status = STATUS_DELIVERING

    def complete(self, tick):
        """Mark the order as delivered.

        Args:
            tick: Simulated tick of the delivery.
        """
        self.complete_tick = tick
        self.status = STATUS_COMPLETED

    @property
    def time_taken(self):
        """Ticks from creation to delivery, or None if not completed."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    @property
    def efficiency(self):
        """Delivery efficiency in units per tick, or None if not completed."""
        taken = self.time_taken
        if taken is None:
            return None
        if taken <= 0:
            return float(self.distance)
        return self.distance / taken

    def to_dict(self):
        """Return a JSON-serialisable dictionary describing the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "res_center": list(self.res_center),
            "cus_center": list(self.cus_center),
            "start_tick": self.start_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
