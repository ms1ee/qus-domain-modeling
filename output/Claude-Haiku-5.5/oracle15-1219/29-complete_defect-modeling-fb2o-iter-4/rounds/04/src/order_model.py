"""Order data model.

An order is created from ``[restaurant_x, restaurant_y, customer_x, customer_y]``
input coordinates (0-800). Coordinates are converted to the centers of their grid
cells for routing and distance calculations.
"""

import logging

import globalvar
from grid_map import GridMap, validate_point

logger = logging.getLogger(__name__)

ORDER_ID_KEY = "order_id_counter"

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_GRID = GridMap()


def _now():
    """Current simulated tick."""
    return int(globalvar.get_value("simulated_time", 0))


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order identifier.
        input_coords: Original ``[rest_x, rest_y, cust_x, cust_y]`` input.
        restaurant_x, restaurant_y: Restaurant grid cell center.
        customer_x, customer_y: Customer grid cell center.
        start_time: Tick at which the order was created.
        assigned_time: Tick at which a rider was assigned (or None).
        completion_time: Tick at which delivery finished (or None).
        distance: Manhattan distance between restaurant and customer centers.
        time_taken: Ticks from creation to completion (or None).
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Assigned rider identifier or None.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order.

        Args:
            res_pos: ``(x, y)`` restaurant location (0-800).
            cus_pos: ``(x, y)`` customer location (0-800).

        Raises:
            ValueError: If coordinates are not integers or are out of range.
        """
        rest_x, rest_y = validate_point(res_pos, "restaurant")
        cust_x, cust_y = validate_point(cus_pos, "customer")
        self.id = int(globalvar.get_value(ORDER_ID_KEY, 0)) + 1
        globalvar.set_value(ORDER_ID_KEY, self.id)
        self.input_coords = [rest_x, rest_y, cust_x, cust_y]
        self.restaurant_x, self.restaurant_y = _GRID.snap(rest_x, rest_y)
        self.customer_x, self.customer_y = _GRID.snap(cust_x, cust_y)
        self.start_time = _now()
        self.assigned_time = None
        self.completion_time = None
        self.distance = (abs(self.restaurant_x - self.customer_x)
                         + abs(self.restaurant_y - self.customer_y))
        self.time_taken = None
        self.status = STATUS_PENDING
        self.rider_id = None
        logger.info("Order #%d created: restaurant=%s customer=%s",
                    self.id, self.restaurant_pos, self.customer_pos)

    @property
    def restaurant_pos(self):
        """Restaurant cell center as ``(x, y)``."""
        return self.restaurant_x, self.restaurant_y

    @property
    def customer_pos(self):
        """Customer cell center as ``(x, y)``."""
        return self.customer_x, self.customer_y

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_time = _now()

    def mark_picking_up(self):
        """Mark that the rider is en route to the restaurant."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self):
        """Mark that the food has been picked up and is en route to the customer."""
        self.status = STATUS_DELIVERING

    def complete(self, completion_time):
        """Finish the order and record delivery efficiency data.

        Args:
            completion_time: Tick of delivery.
        """
        self.completion_time = int(completion_time)
        self.time_taken = self.completion_time - self.start_time
        self.status = STATUS_COMPLETED
        logger.info("Order #%d completed at t=%d (taken %d ticks)",
                    self.id, self.completion_time, self.time_taken)

    def to_dict(self):
        """Serialize the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "input_coords": list(self.input_coords),
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "status": self.status,
            "rider_id": self.rider_id,
        }
