"""Order data model and coordinate conversion.

An order is created from ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` input. Input coordinates are validated against the 0-1000 range
and then snapped to the top-left corner of their grid cell, which is an
integer-hundred intersection within the 800x800 map.
"""

import itertools

import globalvar

MAP_LIMIT = 800
INPUT_LIMIT = 1000
CELL_SIZE = 100

_order_ids = itertools.count(1)


def validate_coordinate(value, name: str = "coordinate") -> int:
    """Check that a coordinate is an integer within 0-1000.

    Args:
        value: Candidate coordinate.
        name: Label used in error messages.

    Returns:
        The validated integer.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(f"{name} must be an integer, got {value!r}")
    if not 0 <= value <= INPUT_LIMIT:
        raise ValueError(
            f"{name} {value} is out of range 0-{INPUT_LIMIT}"
        )
    return value


def to_grid_point(x: int, y: int) -> tuple:
    """Convert an input coordinate to its grid cell top-left corner.

    Coordinates above 800 are clamped to the map edge before snapping.

    Args:
        x: Input X coordinate (0-1000).
        y: Input Y coordinate (0-1000).

    Returns:
        ``(grid_x, grid_y)`` tuple of integer hundreds within 0-800.

    Raises:
        ValueError: If either coordinate is invalid.
    """
    x = validate_coordinate(x, "x")
    y = validate_coordinate(y, "y")
    grid_x = min(x, MAP_LIMIT) // CELL_SIZE * CELL_SIZE
    grid_y = min(y, MAP_LIMIT) // CELL_SIZE * CELL_SIZE
    return grid_x, grid_y


def _unpack_pair(pair, label: str) -> tuple:
    """Return ``pair`` as a 2-tuple, validating its length.

    Args:
        pair: Sequence with two coordinates.
        label: Name used in error messages.

    Returns:
        A ``(x, y)`` tuple.

    Raises:
        ValueError: If the sequence does not contain exactly two items.
    """
    try:
        values = tuple(pair)
    except TypeError as exc:
        raise ValueError(f"{label} must be a coordinate pair") from exc
    if len(values) != 2:
        raise ValueError(f"{label} must contain exactly 2 coordinates")
    return values


class Order:
    """A delivery order from a restaurant to a customer.

    Attributes:
        id: Unique positive order identifier.
        res_pos: Restaurant grid point ``(x, y)``.
        cus_pos: Customer grid point ``(x, y)``.
        start_time: Tick at which the order was created.
        rider_id: Identifier of the assigned rider, or None.
        status: One of ``pending``, ``assigned``, ``picking_up``,
            ``delivering`` or ``completed``.
        pickup_time: Tick at which the rider reached the restaurant.
        complete_time: Tick at which the order was delivered.
        distance: Manhattan distance between restaurant and customer.
    """

    def __init__(self, res_pos, cus_pos, created_at=None):
        """Create an order and convert its coordinates to grid points.

        Args:
            res_pos: Restaurant input ``(x, y)`` in range 0-1000.
            cus_pos: Customer input ``(x, y)`` in range 0-1000.
            created_at: Optional creation tick; defaults to the global time.

        Raises:
            ValueError: If the coordinates are malformed or out of range.
        """
        restaurant = _unpack_pair(res_pos, "restaurant position")
        customer = _unpack_pair(cus_pos, "customer position")
        self.id = next(_order_ids)
        self.res_pos = to_grid_point(*restaurant)
        self.cus_pos = to_grid_point(*customer)
        if created_at is None:
            created_at = globalvar.get_value("time")
        self.start_time = created_at
        self.rider_id = None
        self.status = "pending"
        self.pickup_time = None
        self.complete_time = None
        self.distance = (
            abs(self.cus_pos[0] - self.res_pos[0])
            + abs(self.cus_pos[1] - self.res_pos[1])
        )

    def assign_to(self, rider_id: int) -> None:
        """Assign the order to the rider with ``rider_id``.

        Records the rider id and status, and appends this order to the
        matching rider's ``orders`` list if it is not already present. An
        order is never added to the same rider twice.

        Args:
            rider_id: Identifier of the assigned rider.
        """
        self.rider_id = rider_id
        self.status = "assigned"
        try:
            riders = globalvar.get_value("riders")
        except KeyError:
            riders = []
        for rider in riders:
            if rider.rider_id == rider_id:
                if not any(order is self for order in rider.orders):
                    rider.orders.append(self)
                break

    def mark_picked_up(self, time: int) -> None:
        """Record the tick at which the rider reached the restaurant.

        Args:
            time: Current simulated tick.
        """
        self.pickup_time = time
        self.status = "delivering"

    def complete(self, time: int) -> None:
        """Mark the order as delivered and record the completion tick.

        Args:
            time: Current simulated tick.
        """
        self.complete_time = time
        self.status = "completed"

    @property
    def time_taken(self):
        """Ticks elapsed from creation to delivery, or None if unfinished."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    @property
    def efficiency(self):
        """Delivery efficiency in map units per tick, or None if unfinished."""
        if self.time_taken is None:
            return None
        return self.distance / max(self.time_taken, 1)

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the order.

        Returns:
            Dictionary with the order's core fields.
        """
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "rider_id": self.rider_id,
            "status": self.status,
            "pickup_time": self.pickup_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
        }

    def __repr__(self) -> str:
        return (
            f"Order(id={self.id}, res={self.res_pos}, cus={self.cus_pos}, "
            f"status={self.status!r})"
        )
