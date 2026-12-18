"""Order data model and coordinate conversion."""

import itertools

_order_ids = itertools.count(1)


def to_grid_center(value):
    """Convert a coordinate to the centre of its 100-unit grid cell.

    The conversion follows the PRD formula exactly:
    ``center = (value // 100) * 100 + 50``. Range validation (0-800) is the
    responsibility of the input layer.

    Args:
        value: Integer coordinate.

    Returns:
        Integer centre coordinate.

    Raises:
        TypeError: If ``value`` is not an integer.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError("coordinate must be an integer")
    return (value // 100) * 100 + 50


def _parse_point(point):
    """Return ``(x, y)`` from a two-element sequence."""
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError("a point must contain exactly two coordinates")
    return x, y


class Order:
    """A food delivery order with restaurant and customer locations.

    Coordinates given at creation are converted to grid cell centres. The
    input order is ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Attributes:
        id: Unique order identifier.
        restaurant_x, restaurant_y: Restaurant cell-centre coordinates.
        customer_x, customer_y: Customer cell-centre coordinates.
        start_time: Tick at which the order was created.
        completion_time: Tick at which delivery finished, or None.
        distance: Units travelled by the rider for this order.
        time_taken: Ticks from creation to completion, or None.
        rider_id: Identifier of the assigned rider, or None.
        status: One of "pending", "assigned", "picking_up", "delivering",
            "completed", or "rejected".
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order.

        Args:
            res_pos: Restaurant location ``(x, y)``.
            cus_pos: Customer location ``(x, y)``.

        Raises:
            TypeError: If a coordinate is not an integer.
            ValueError: If a point does not contain two coordinates.
        """
        rx, ry = _parse_point(res_pos)
        cx, cy = _parse_point(cus_pos)
        self.id = next(_order_ids)
        self.restaurant_x = to_grid_center(rx)
        self.restaurant_y = to_grid_center(ry)
        self.customer_x = to_grid_center(cx)
        self.customer_y = to_grid_center(cy)
        self.start_time = 0
        self.completion_time = None
        self.distance = 0
        self.time_taken = None
        self.rider_id = None
        self.status = "pending"

    @property
    def restaurant_pos(self):
        """Return the restaurant cell-centre as ``(x, y)``."""
        return (self.restaurant_x, self.restaurant_y)

    @property
    def customer_pos(self):
        """Return the customer cell-centre as ``(x, y)``."""
        return (self.customer_x, self.customer_y)

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = rider_id
        self.status = "assigned"

    def complete(self, completion_time, distance):
        """Record delivery completion and efficiency data.

        Args:
            completion_time: Tick at which the customer was served.
            distance: Total units the rider travelled for this order.
        """
        self.completion_time = completion_time
        self.distance = distance
        self.time_taken = completion_time - self.start_time
        self.status = "completed"

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "rider_id": self.rider_id,
            "status": self.status,
        }
