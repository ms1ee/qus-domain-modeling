"""Order data model and coordinate validation helpers."""

import itertools
import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

COORD_MIN = 0
COORD_MAX = 800

_order_ids = itertools.count(1)


def _check_int(value, label):
    """Validate that ``value`` is an integer coordinate in range.

    Args:
        value: Candidate coordinate.
        label: Human readable name used in error messages.

    Returns:
        int: The validated coordinate.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool):
        raise ValueError(f"{label} coordinate must be an integer")
    if isinstance(value, float) and value.is_integer():
        value = int(value)
    if not isinstance(value, int):
        raise ValueError(f"{label} coordinate must be an integer")
    if not COORD_MIN <= value <= COORD_MAX:
        raise ValueError(
            f"{label} coordinate {value} is outside {COORD_MIN}-{COORD_MAX}"
        )
    return value


def parse_point(point, label):
    """Validate an (x, y) pair of integer coordinates.

    Args:
        point: Sequence of two values.
        label: Name used in error messages (e.g. "restaurant").

    Returns:
        tuple[int, int]: Validated raw point.

    Raises:
        ValueError: If the point is malformed or out of range.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError(f"{label} location must be an (x, y) pair") from None
    return _check_int(x, label), _check_int(y, label)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_res_pos: Restaurant coordinates as entered by the user.
        raw_cus_pos: Customer coordinates as entered by the user.
        res_pos: Restaurant grid cell centre.
        cus_pos: Customer grid cell centre.
        distance: Manhattan distance between restaurant and customer.
        status: One of created, assigned, picking_up, delivering,
            completed, rejected.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_time: Tick of rider assignment, or None.
        pickup_time: Tick of arrival at the restaurant, or None.
        complete_time: Tick of delivery to the customer, or None.
    """

    def __init__(self, res_pos, cus_pos, start_time=0):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: (x, y) restaurant coordinates in 0-800.
            cus_pos: (x, y) customer coordinates in 0-800.
            start_time: Simulation tick at creation.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        self.id = next(_order_ids)
        self.raw_res_pos = parse_point(res_pos, "restaurant")
        self.raw_cus_pos = parse_point(cus_pos, "customer")
        self.res_pos = PathPlanner.snap(*self.raw_res_pos)
        self.cus_pos = PathPlanner.snap(*self.raw_cus_pos)
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        self.status = "created"
        self.rider_id = None
        self.start_time = int(start_time)
        self.assigned_time = None
        self.pickup_time = None
        self.complete_time = None
        logger.info(
            "Order %d created: restaurant=%s customer=%s",
            self.id, self.res_pos, self.cus_pos,
        )

    def assign_to(self, rider_id, tick=None):
        """Record the rider assigned to this order.

        The caller is responsible for appending the order to rider.orders.

        Args:
            rider_id: Identifier of the chosen rider.
            tick: Assignment tick (defaults to the global tick).
        """
        if tick is None:
            tick = globalvar.get_value("tick", 0)
        self.rider_id = rider_id
        self.assigned_time = tick
        self.status = "assigned"

    def start_pickup(self):
        """Mark that the rider is heading to the restaurant."""
        self.status = "picking_up"

    def mark_picked_up(self, tick):
        """Mark arrival at the restaurant and start delivery.

        Args:
            tick: Current simulation tick.
        """
        self.pickup_time = tick
        self.status = "delivering"

    def complete(self, tick):
        """Mark the order as delivered to the customer.

        Args:
            tick: Current simulation tick.
        """
        self.complete_time = tick
        self.status = "completed"
        logger.info("Order %d completed at tick %d", self.id, tick)

    def reject(self):
        """Mark the order as rejected because no rider could take it."""
        self.status = "rejected"

    @property
    def time_taken(self):
        """Ticks from creation to completion, or None if not completed."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    @property
    def efficiency(self):
        """Delivery efficiency as distance covered per tick, or None."""
        taken = self.time_taken
        if not taken:
            return None
        return self.distance / taken

    def to_dict(self):
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            dict: Order fields.
        """
        return {
            "id": self.id,
            "restaurant": list(self.raw_res_pos),
            "customer": list(self.raw_cus_pos),
            "restaurant_grid": list(self.res_pos),
            "customer_grid": list(self.cus_pos),
            "distance": self.distance,
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status!r}, rider={self.rider_id})"
