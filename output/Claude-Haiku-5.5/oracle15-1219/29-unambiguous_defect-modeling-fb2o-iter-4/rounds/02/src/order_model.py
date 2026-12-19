"""Order data model.

An order stores restaurant and customer locations as grid cell centers,
its lifecycle status, timing data and delivery efficiency metrics.
"""

import itertools

import globalvar
from grid import Grid

_GRID = Grid()

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _current_tick():
    """Return the simulated clock value stored in the global variables."""
    return int(globalvar.get_value("current_tick", 0) or 0)


def _parse_point(point, label):
    """Convert a two-element sequence into an (int, int) tuple.

    Raises:
        ValueError: If the point is not a pair of integers.
    """
    try:
        x, y = point
        return int(x), int(y)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{label} must be a pair of integers") from exc


class Order:
    """A food delivery order from a restaurant to a customer."""

    _id_sequence = itertools.count(1)

    def __init__(self, res_pos, cus_pos):
        """Create an order.

        Args:
            res_pos: (x, y) restaurant location. It is snapped to a cell center.
            cus_pos: (x, y) customer location. It is snapped to a cell center.

        Raises:
            ValueError: If either position is not a pair of integers.
        """
        restaurant = _parse_point(res_pos, "restaurant position")
        customer = _parse_point(cus_pos, "customer position")

        self.id = next(Order._id_sequence)
        self.res_pos = _GRID.to_cell_center(*restaurant)
        self.cus_pos = _GRID.to_cell_center(*customer)
        self.restaurant_x, self.restaurant_y = self.res_pos
        self.customer_x, self.customer_y = self.cus_pos

        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = _current_tick()
        self.completion_time = None
        self.distance = 0.0
        self.time_taken = None
        self.efficiency = 0.0

    def assign_to(self, rider_id):
        """Assign the order to a rider.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def complete(self, tick):
        """Mark the order as delivered and record timing and efficiency.

        Args:
            tick: Simulated time of delivery.
        """
        self.completion_time = int(tick)
        self.time_taken = max(0, self.completion_time - self.start_time)
        self.efficiency = (self.distance / self.time_taken) if self.time_taken else 0.0
        self.status = STATUS_COMPLETED

    def to_dict(self):
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
            "rider_id": self.rider_id,
            "status": self.status,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status!r})"
