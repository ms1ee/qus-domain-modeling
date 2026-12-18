"""Order data model and coordinate helpers."""

import itertools

from globalvar import get_value

GRID_SIZE = 800
CELL_SIZE = 100

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


class Point(tuple):
    """An ``(x, y)`` coordinate that also compares equal to a two-item list."""

    def __new__(cls, x, y):
        return super().__new__(cls, (x, y))

    def __eq__(self, other):
        if isinstance(other, list):
            return list(self) == other
        return tuple.__eq__(self, other)

    def __ne__(self, other):
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        return not result

    __hash__ = tuple.__hash__


def snap_to_grid(value: int) -> int:
    """Snap a coordinate to the nearest street intersection value.

    Input is clamped to the 0-800 range and rounded to the nearest multiple
    of 100 (for example 149 -> 100, 150 -> 200).

    Args:
        value: Raw coordinate value.

    Returns:
        Snapped integer coordinate in ``[0, 800]``.
    """
    clamped = max(0, min(GRID_SIZE, int(value)))
    snapped = ((clamped + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
    return max(0, min(GRID_SIZE, snapped))


def manhattan(a: tuple, b: tuple) -> int:
    """Return the Manhattan distance between two ``(x, y)`` points.

    Args:
        a: First point.
        b: Second point.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def validate_coordinates(values) -> list:
    """Validate an ``[restaurant_x, restaurant_y, customer_x, customer_y]`` list.

    Args:
        values: Sequence of four values.

    Returns:
        List of four validated integers.

    Raises:
        ValueError: If the length is wrong, a value is not an integer, or a
            value is outside 0-800.
    """
    values = list(values)
    if len(values) != 4:
        raise ValueError("Expected exactly 4 coordinates: restaurant_x restaurant_y customer_x customer_y.")
    result = []
    for value in values:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"Coordinate '{value}' is not an integer.")
        if not 0 <= value <= GRID_SIZE:
            raise ValueError(f"Coordinate {value} is out of range 0-{GRID_SIZE}.")
        result.append(value)
    return result


def _current_time() -> int:
    """Return the current simulated tick."""
    return int(get_value("simulated_time", 0) or 0)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id (int): Unique order identifier.
        res_pos (Point): Restaurant ``(x, y)`` snapped to the street grid.
        cus_pos (Point): Customer ``(x, y)`` snapped to the street grid.
        start_time (int): Tick at which the order was created.
        distance (float): Manhattan distance from restaurant to customer.
        time_taken (int): Ticks from creation to completion (0 until completed).
        completion_time (int | None): Tick of delivery, or None.
        status (str): One of the ``STATUS_*`` constants.
        rider_id (int | None): Assigned rider identifier.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and transform its coordinates onto the grid.

        Args:
            res_pos: Restaurant ``(x, y)`` input coordinates.
            cus_pos: Customer ``(x, y)`` input coordinates.
        """
        self.id = next(_ORDER_IDS)
        self.res_pos = Point(snap_to_grid(res_pos[0]), snap_to_grid(res_pos[1]))
        self.cus_pos = Point(snap_to_grid(cus_pos[0]), snap_to_grid(cus_pos[1]))
        self.start_time = _current_time()
        self.distance = float(manhattan(self.res_pos, self.cus_pos))
        self.time_taken = 0
        self.completion_time = None
        self.status = STATUS_CREATED
        self.rider_id = None

    def assign_to(self, rider_id: int) -> None:
        """Record the rider this order is assigned to.

        The caller is responsible for appending the order to ``rider.orders``.

        Args:
            rider_id: Identifier of the rider receiving the order.
        """
        self.rider_id = int(rider_id)
        self.status = STATUS_ASSIGNED

    def mark_picked_up(self) -> None:
        """Mark the order as picked up and on its way to the customer."""
        self.status = STATUS_DELIVERING

    def mark_picking_up(self) -> None:
        """Mark the order as being collected from the restaurant."""
        self.status = STATUS_PICKING_UP

    def complete(self, completion_time: int) -> None:
        """Mark the order as delivered and compute its timing data.

        Args:
            completion_time: Tick at which delivery happened.
        """
        self.completion_time = int(completion_time)
        self.time_taken = max(0, self.completion_time - self.start_time)
        self.status = STATUS_COMPLETED

    @property
    def delivery_efficiency(self) -> float:
        """Distance covered per tick for a completed order (0.0 if not applicable)."""
        if self.time_taken <= 0:
            return 0.0
        return self.distance / self.time_taken

    @property
    def is_active(self) -> bool:
        """True while the order has not been completed."""
        return self.status != STATUS_COMPLETED

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "completion_time": self.completion_time,
            "status": self.status,
            "rider_id": self.rider_id,
        }

    def __repr__(self) -> str:
        return (f"Order(id={self.id}, res={tuple(self.res_pos)}, "
                f"cus={tuple(self.cus_pos)}, status={self.status})")
