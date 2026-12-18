"""Order data model: coordinate validation, grid conversion and lifecycle.

Order lifecycle statuses:
    pending     -- created, waiting for a rider
    assigned    -- appended to a rider's order list, not yet started
    picking_up  -- rider is travelling to the restaurant
    delivering  -- rider has the food and travels to the customer
    completed   -- delivered to the customer (kept as history)
"""

import itertools
import logging

from config import CONFIG
from globalvar import get_value
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_order_ids = itertools.count(1)


def _now():
    """Return the current simulated tick."""
    return get_value("time") or 0


def validate_coordinate(value):
    """Validate a single input coordinate.

    Args:
        value: The coordinate to validate.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"coordinate must be an integer, got {value!r}")
    low, high = CONFIG["input_min"], CONFIG["input_max"]
    if not low <= value <= high:
        raise ValueError(f"coordinate {value} is outside the range {low}-{high}")
    return value


def to_grid_point(x, y):
    """Convert an input coordinate to the top-left corner of its grid cell.

    Args:
        x: Integer X coordinate.
        y: Integer Y coordinate.

    Returns:
        Tuple (grid_x, grid_y) of multiples of the cell size, clamped to the map.
    """
    cell = CONFIG["cell_size"]
    limit = CONFIG["map_size"]
    grid_x = min((x // cell) * cell, limit)
    grid_y = min((y // cell) * cell, limit)
    return grid_x, grid_y


def _validate_point(point):
    """Validate a 2-element coordinate pair."""
    try:
        x, y = point
    except (TypeError, ValueError) as exc:
        raise ValueError(f"point must have exactly two coordinates: {point!r}") from exc
    return validate_coordinate(x), validate_coordinate(y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique integer order ID.
        raw_res_pos: Validated input restaurant coordinates.
        raw_cus_pos: Validated input customer coordinates.
        res_pos: Restaurant grid point (top-left corner of its cell).
        cus_pos: Customer grid point (top-left corner of its cell).
        status: One of the STATUS_* constants; "completed" after delivery.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick when the order was created.
        assigned_time: Tick when the order was assigned to a rider.
        pickup_time: Tick when the rider arrived at the restaurant.
        completion_time: Tick when the order was delivered.
        distance: Manhattan distance between restaurant and customer grid points.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and convert its coordinates to grid points.

        Args:
            res_pos: (x, y) restaurant location, integers in 0-1000.
            cus_pos: (x, y) customer location, integers in 0-1000.

        Raises:
            ValueError: If a coordinate is not an integer or is out of range.
        """
        raw_res = _validate_point(res_pos)
        raw_cus = _validate_point(cus_pos)
        self.id = next(_order_ids)
        self.raw_res_pos = raw_res
        self.raw_cus_pos = raw_cus
        self.res_pos = to_grid_point(*raw_res)
        self.cus_pos = to_grid_point(*raw_cus)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = _now()
        self.assigned_time = None
        self.pickup_time = None
        self.completion_time = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        logger.info("Order %d created: restaurant=%s customer=%s",
                    self.id, self.res_pos, self.cus_pos)

    def assign_to(self, rider_id):
        """Mark the order as assigned to a rider.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: ID of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_time = _now()
        logger.info("Order %d assigned to rider %d", self.id, rider_id)

    def start_pickup(self, time_tick):
        """Record that the rider has started travelling to the restaurant.

        Args:
            time_tick: Current simulated tick.
        """
        self.status = STATUS_PICKING_UP

    def arrive_pickup(self, time_tick):
        """Record that the rider has arrived at the restaurant.

        Args:
            time_tick: Current simulated tick.
        """
        self.status = STATUS_DELIVERING
        self.pickup_time = time_tick

    def complete(self, time_tick):
        """Mark the order as delivered and completed.

        Args:
            time_tick: Current simulated tick.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = time_tick
        logger.info("Order %d completed at tick %d", self.id, time_tick)

    def time_taken(self):
        """Return the number of ticks from creation to completion.

        Returns:
            Integer number of ticks, or None if the order is not completed.
        """
        if self.completion_time is None:
            return None
        return self.completion_time - self.start_time

    def efficiency(self):
        """Return delivery efficiency as distance units per tick.

        Returns:
            Float efficiency, or None if the order is not completed or took zero ticks.
        """
        taken = self.time_taken()
        if not taken:
            return None
        return round(self.distance / taken, 2)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order.

        Returns:
            Dictionary with the order's fields.
        """
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken(),
            "efficiency": self.efficiency(),
        }
