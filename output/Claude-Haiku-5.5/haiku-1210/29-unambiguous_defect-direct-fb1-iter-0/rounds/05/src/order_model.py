"""Order data model and coordinate conversion.

User input ``[restaurant_x, restaurant_y, customer_x, customer_y]`` lies in
the range 0-800. Each coordinate is converted to the center of its 100-unit
grid cell: ``center = (value // 100) * 100 + 50``.
"""

import globalvar
from constants import CELL_SIZE, GRID_SIZE, MAP_SIZE
from path_planner import PathPlanner


def _to_int(value, name):
    """Convert ``value`` to int, rejecting booleans and non-numeric input."""
    if isinstance(value, bool):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    try:
        return int(value)
    except (TypeError, ValueError):
        raise ValueError(f"{name} must be an integer, got {value!r}") from None


def _check_range(coord, name):
    """Ensure the coordinate lies within the map bounds."""
    if not 0 <= coord <= MAP_SIZE:
        raise ValueError(f"{name} {coord} is outside the range 0-{MAP_SIZE}")
    return coord


def to_grid_center(value):
    """Convert a raw coordinate (0-800) to its grid cell center.

    Args:
        value: Raw coordinate.

    Returns:
        Cell center coordinate, e.g. 0-99 -> 50, 100-199 -> 150.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    coord = _check_range(_to_int(value, "coordinate"), "coordinate")
    cell = min(coord // CELL_SIZE, GRID_SIZE - 1)
    return cell * CELL_SIZE + CELL_SIZE // 2


def validate_coordinates(values):
    """Validate a flat list of four integer coordinates.

    Args:
        values: Sequence ``[restaurant_x, restaurant_y, customer_x, customer_y]``.

    Returns:
        List of four validated integers.

    Raises:
        ValueError: If the length, type or range is invalid.
    """
    if len(values) != 4:
        raise ValueError("exactly four coordinates are required")
    return [_check_range(_to_int(v, "coordinate"), "coordinate") for v in values]


def _validate_point(point):
    """Validate an (x, y) pair of raw coordinates."""
    if len(point) != 2:
        raise ValueError("a point needs exactly two coordinates")
    x, y = validate_coordinates([point[0], point[1], 0, 0])[:2]
    return (x, y)


class Order:
    """A food delivery order from a restaurant to a customer."""

    def __init__(self, res_pos, cus_pos):
        """Create an order and convert its coordinates to grid centers.

        Args:
            res_pos: Raw restaurant coordinates ``[x, y]`` (0-800).
            cus_pos: Raw customer coordinates ``[x, y]`` (0-800).

        Raises:
            ValueError: If coordinates are invalid.
        """
        self.raw_restaurant = _validate_point(res_pos)
        self.raw_customer = _validate_point(cus_pos)
        self.res_pos = (to_grid_center(self.raw_restaurant[0]),
                        to_grid_center(self.raw_restaurant[1]))
        self.cus_pos = (to_grid_center(self.raw_customer[0]),
                        to_grid_center(self.raw_customer[1]))

        counter = int(globalvar.get_value("order_counter", 0)) + 1
        globalvar.set_value("order_counter", counter)
        self.id = counter

        self.status = "pending"
        self.rider_id = None
        self.created_tick = int(globalvar.get_value("tick", 0))
        self.accepted_tick = None
        self.completed_tick = None
        self.time_taken = None
        self.distance = PathPlanner().path_length(self.res_pos, self.cus_pos)
        self.efficiency = None

    def assign_to(self, rider_id):
        """Record the rider assigned to this order.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = "assigned"
        self.accepted_tick = int(globalvar.get_value("tick", 0))

    def complete(self, tick):
        """Mark the order completed and compute delivery efficiency.

        Args:
            tick: Simulated tick at which the customer received the order.
        """
        self.status = "completed"
        self.completed_tick = tick
        start = self.accepted_tick if self.accepted_tick is not None \
            else self.created_tick
        self.time_taken = max(0, tick - start)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "accepted_tick": self.accepted_tick,
            "completed_tick": self.completed_tick,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
