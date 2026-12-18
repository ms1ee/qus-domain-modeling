"""Order data model with coordinate normalisation and lifecycle tracking."""

import itertools
import logging

import globalvar
from grid_map import snap_to_cell_origin, validate_coordinate

LOGGER = logging.getLogger(__name__)

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKING_UP = "picking_up"
ORDER_DELIVERING = "delivering"
ORDER_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def _current_tick():
    """Return the current simulation tick."""
    return int(globalvar.get_value("current_tick", 0) or 0)


def _parse_point(point, label):
    """Validate a ``[x, y]`` pair and return it as a tuple of integers."""
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError(f"{label} location must contain exactly two values")
    return (
        validate_coordinate(point[0], f"{label} x"),
        validate_coordinate(point[1], f"{label} y"),
    )


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Snapped restaurant location.
        customer_x, customer_y: Snapped customer location.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Identifier of the assigned rider, or None.
        start_time: Tick at which the order was created.
        completion_time: Tick at which the order was delivered, or None.
        distance: Street (Manhattan) distance from restaurant to customer.
        time_taken: Ticks from creation to delivery, or None.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from raw user coordinates.

        Args:
            res_pos: ``[restaurant_x, restaurant_y]`` in the range 0-800.
            cus_pos: ``[customer_x, customer_y]`` in the range 0-800.

        Raises:
            ValueError: If the coordinates are malformed or out of range.
        """
        rx_raw, ry_raw = _parse_point(res_pos, "restaurant")
        cx_raw, cy_raw = _parse_point(cus_pos, "customer")
        self.id = next(_ORDER_IDS)
        self.restaurant_x, self.restaurant_y = snap_to_cell_origin(rx_raw, ry_raw)
        self.customer_x, self.customer_y = snap_to_cell_origin(cx_raw, cy_raw)
        self.status = ORDER_PENDING
        self.rider_id = None
        self.start_time = _current_tick()
        self.completion_time = None
        self.distance = float(
            abs(self.restaurant_x - self.customer_x)
            + abs(self.restaurant_y - self.customer_y)
        )
        self.time_taken = None
        LOGGER.debug("Created order %s", self.id)

    @property
    def restaurant_pos(self):
        """Return the restaurant location as a tuple."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self):
        """Return the customer location as a tuple."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``."""
        self.rider_id = int(rider_id)
        self.status = ORDER_ASSIGNED

    def complete(self, tick):
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Simulation tick of delivery.
        """
        self.status = ORDER_COMPLETED
        self.completion_time = tick
        self.time_taken = tick - self.start_time

    def is_completed(self):
        """Return True when the order has been delivered."""
        return self.status == ORDER_COMPLETED

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status}, rider={self.rider_id})"
