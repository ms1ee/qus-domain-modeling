"""Order data model and coordinate conversion helpers."""

import itertools

import config

_order_ids = itertools.count(1)


def validate_coordinate(value):
    """Validate a raw map coordinate.

    Args:
        value: Candidate coordinate.

    Returns:
        int: The validated coordinate.

    Raises:
        TypeError: If the value is not an integer.
        ValueError: If the value is outside 0-800.
    """
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"coordinate must be an integer, got {value!r}")
    if not 0 <= value <= config.MAP_SIZE:
        raise ValueError(
            f"coordinate {value} out of range 0-{config.MAP_SIZE}"
        )
    return value


def to_grid_center(value):
    """Convert a raw coordinate to the centre of its grid cell.

    Uses ``center = (value // 100) * 100 + 50``. The value 800 belongs to
    the last cell, so it is clamped to cell 7.

    Args:
        value (int): Raw coordinate in range 0-800.

    Returns:
        int: Cell centre coordinate.
    """
    validate_coordinate(value)
    cell = min(value // config.CELL_SIZE, config.GRID_SIZE - 1)
    return cell * config.CELL_SIZE + config.CELL_CENTER_OFFSET


def manhattan(point_a, point_b):
    """Return the Manhattan distance between two points.

    Args:
        point_a (tuple): (x, y).
        point_b (tuple): (x, y).

    Returns:
        int: Distance in map units.
    """
    return abs(point_a[0] - point_b[0]) + abs(point_a[1] - point_b[1])


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id (int): Unique order identifier.
        res_pos (tuple): Restaurant grid-centre position (x, y).
        cus_pos (tuple): Customer grid-centre position (x, y).
        raw_res (tuple): Restaurant position as entered by the user.
        raw_cus (tuple): Customer position as entered by the user.
        start_time (int): Tick at which the order was created.
        complete_time (int or None): Tick at which delivery finished.
        rider_id (int or None): Assigned rider identifier.
        status (str): One of the status constants below.
    """

    CREATED = "created"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    def __init__(self, res_pos, cus_pos, start_time=0):
        """Create a new order.

        Args:
            res_pos (sequence): Restaurant raw coordinates [x, y] (0-800).
            cus_pos (sequence): Customer raw coordinates [x, y] (0-800).
            start_time (int): Creation tick.

        Raises:
            ValueError: If the position sequences do not have two items.
            TypeError: If a coordinate is not an integer.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("each position must contain exactly two values")
        self.id = next(_order_ids)
        self.raw_res = (validate_coordinate(res_pos[0]),
                        validate_coordinate(res_pos[1]))
        self.raw_cus = (validate_coordinate(cus_pos[0]),
                        validate_coordinate(cus_pos[1]))
        self.res_pos = (to_grid_center(self.raw_res[0]),
                        to_grid_center(self.raw_res[1]))
        self.cus_pos = (to_grid_center(self.raw_cus[0]),
                        to_grid_center(self.raw_cus[1]))
        self.start_time = int(start_time)
        self.complete_time = None
        self.rider_id = None
        self.status = self.CREATED

    @property
    def distance(self):
        """int: Manhattan distance from restaurant to customer."""
        return manhattan(self.res_pos, self.cus_pos)

    @property
    def time_taken(self):
        """int or None: Ticks from order creation to completion."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    def assign_to(self, rider_id):
        """Assign the order to a rider.

        Args:
            rider_id (int): Identifier of the rider.
        """
        self.rider_id = rider_id
        self.status = self.ASSIGNED

    def mark_picking_up(self):
        """Mark the order as being picked up from the restaurant."""
        self.status = self.PICKING_UP

    def mark_delivering(self):
        """Mark the order as being delivered to the customer."""
        self.status = self.DELIVERING

    def mark_completed(self, tick):
        """Mark the order as delivered and record the completion time.

        Args:
            tick (int): Simulation tick at which delivery finished.
        """
        self.status = self.COMPLETED
        self.complete_time = int(tick)

    def to_dict(self):
        """Serialise the order to a JSON-compatible dictionary.

        Returns:
            dict: Order details.
        """
        return {
            "id": self.id,
            "start_time": self.start_time,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "distance": self.distance,
            "time_taken": self.time_taken,
            "complete_time": self.complete_time,
            "rider_id": self.rider_id,
            "status": self.status,
        }
