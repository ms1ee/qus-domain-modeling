"""Order data model for the food delivery dispatch system.

An order is described by the input format
``[restaurant_x, restaurant_y, customer_x, customer_y]`` with coordinates
in the range 0-800. The raw coordinates are kept for display, and the
grid cell centres are used for routing.
"""

import itertools

import config
import globalvar
from path_planner import manhattan, to_grid_center

_id_counter = itertools.count(1)

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"
ORDER_UNASSIGNED = "unassigned"


def validate_coordinates(coords):
    """Validate a list of four integer coordinates.

    Args:
        coords: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Returns:
        A list of four ints.

    Raises:
        ValueError: If the length is wrong, a value is not an integer, or a
            value lies outside ``0..MAP_SIZE``.
    """
    values = list(coords)
    if len(values) != 4:
        raise ValueError("Expected exactly four coordinates: "
                         "restaurant_x restaurant_y customer_x customer_y")
    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Coordinate {value!r} is not an integer")
        if not 0 <= value <= config.MAP_SIZE:
            raise ValueError(f"Coordinate {value} is outside the range "
                             f"0-{config.MAP_SIZE}")
        result.append(value)
    return result


def reset_order_counter(next_id):
    """Restart the order ID sequence at ``next_id``.

    Args:
        next_id: The next order ID to hand out.
    """
    global _id_counter
    _id_counter = itertools.count(next_id)


class Order:
    """A single food delivery order.

    Attributes:
        id: Unique integer identifier.
        res_pos: Raw restaurant coordinate ``(x, y)``.
        cus_pos: Raw customer coordinate ``(x, y)``.
        res_center: Grid cell centre of the restaurant.
        cus_center: Grid cell centre of the customer.
        status: One of pending, assigned, picking_up, delivering,
            completed, unassigned.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        accepted_time: Tick at which the rider accepted the order.
        picked_up_time: Tick at which the rider reached the restaurant.
        completion_time: Tick at which delivery completed.
        distance: Manhattan distance between restaurant and customer centres.
        time_taken: Ticks from creation to completion.
        efficiency: Distance covered per tick (delivery efficiency).
        route: List of recorded positions travelled for this order.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw map coordinates.

        Args:
            res_pos: Restaurant coordinate ``[x, y]`` (0-800).
            cus_pos: Customer coordinate ``[x, y]`` (0-800).
        """
        self.id = next(_id_counter)
        self.res_pos = (int(res_pos[0]), int(res_pos[1]))
        self.cus_pos = (int(cus_pos[0]), int(cus_pos[1]))
        self.res_center = to_grid_center(*self.res_pos)
        self.cus_center = to_grid_center(*self.cus_pos)
        self.status = ORDER_PENDING
        self.rider_id = None
        self.start_time = globalvar.get_value("tick", 0)
        self.accepted_time = None
        self.picked_up_time = None
        self.completion_time = None
        self.distance = manhattan(self.res_center, self.cus_center)
        self.time_taken = None
        self.efficiency = None
        self.route = []

    def assign_to(self, rider_id):
        """Record that this order has been assigned to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = ORDER_ASSIGNED

    def complete(self, tick):
        """Mark the order as delivered and compute delivery metrics.

        Args:
            tick: Simulated time of delivery.
        """
        self.status = ORDER_COMPLETED
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 3)
        else:
            self.efficiency = float(self.distance)

    def to_dict(self):
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            Dictionary describing this order.
        """
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "res_center": list(self.res_center),
            "cus_center": list(self.cus_center),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "accepted_time": self.accepted_time,
            "picked_up_time": self.picked_up_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
            "route": [list(point) for point in self.route],
        }

    @classmethod
    def from_dict(cls, data):
        """Rebuild an order from a dictionary produced by ``to_dict``.

        Args:
            data: Dictionary with order fields.

        Returns:
            A restored Order instance.
        """
        order = cls(data["res_pos"], data["cus_pos"])
        order.id = int(data["id"])
        order.status = data.get("status", ORDER_PENDING)
        order.rider_id = data.get("rider_id")
        order.start_time = data.get("start_time", 0)
        order.accepted_time = data.get("accepted_time")
        order.picked_up_time = data.get("picked_up_time")
        order.completion_time = data.get("completion_time")
        order.time_taken = data.get("time_taken")
        order.efficiency = data.get("efficiency")
        order.route = [tuple(point) for point in data.get("route", [])]
        return order

    def __repr__(self):
        """Return a short debugging representation."""
        return f"Order(id={self.id}, status={self.status!r})"
