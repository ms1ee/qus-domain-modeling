"""Order data model and coordinate conversion helpers."""

import math

GRID_MAX = 800
CELL_SIZE = 100
MAX_CELL_INDEX = 7


def to_grid_center(value):
    """Convert a raw coordinate to the center of its grid cell.

    Values are clamped to 0-800. The result follows
    ``center = (value // 100) * 100 + 50`` with the cell index capped at 7.

    Args:
        value: Raw integer coordinate.

    Returns:
        The integer center coordinate of the containing cell.
    """
    clamped = min(max(int(value), 0), GRID_MAX)
    index = min(clamped // CELL_SIZE, MAX_CELL_INDEX)
    return index * CELL_SIZE + CELL_SIZE // 2


def to_grid_point(x, y):
    """Convert a raw (x, y) pair to the center of its grid cell."""
    return (to_grid_center(x), to_grid_center(y))


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique positive integer identifier.
        res_pos: Restaurant grid-center (x, y).
        cus_pos: Customer grid-center (x, y).
        status: One of "pending", "assigned", "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        finish_time: Tick at which the order was completed, or None.
        distance: Straight-line distance between restaurant and customer.
    """

    _id_counter = 0

    PENDING = "pending"
    ASSIGNED = "assigned"
    COMPLETED = "completed"

    def __init__(self, res_pos, cus_pos, start_time=0):
        """Create an order and convert its coordinates to grid centers.

        Args:
            res_pos: Restaurant (x, y) in the range 0-800.
            cus_pos: Customer (x, y) in the range 0-800.
            start_time: Tick at which the order is created.

        Raises:
            ValueError: If a position does not contain exactly two values.
        """
        if len(res_pos) != 2 or len(cus_pos) != 2:
            raise ValueError("positions must be (x, y) pairs")
        Order._id_counter += 1
        self.id = Order._id_counter
        self.res_pos = to_grid_point(res_pos[0], res_pos[1])
        self.cus_pos = to_grid_point(cus_pos[0], cus_pos[1])
        self.status = Order.PENDING
        self.rider_id = None
        self.start_time = start_time
        self.finish_time = None
        dx = self.cus_pos[0] - self.res_pos[0]
        dy = self.cus_pos[1] - self.res_pos[1]
        self.distance = round(math.hypot(dx, dy), 1)

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: ID of the rider stored in the global rider list.

        Returns:
            The Rider object that received the order.

        Raises:
            ValueError: If the rider does not exist or the order is completed.
        """
        import globalvar  # local import keeps module dependencies minimal

        if self.status == Order.COMPLETED:
            raise ValueError(f"Order {self.id} is already completed")
        riders = globalvar.get_value("riders") or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise ValueError(f"Rider {rider_id} does not exist")
        self.rider_id = rider_id
        self.status = Order.ASSIGNED
        rider.orders.append(self)
        return rider

    def complete(self, finish_time):
        """Mark the order as delivered.

        Args:
            finish_time: Tick at which delivery finished.
        """
        self.status = Order.COMPLETED
        self.finish_time = finish_time

    def duration(self):
        """Return the number of ticks taken, or None if still in progress."""
        if self.finish_time is None:
            return None
        return self.finish_time - self.start_time

    def efficiency(self):
        """Return distance covered per tick, or None if not completed or instant."""
        duration = self.duration()
        if not duration:
            return None
        return round(self.distance / duration, 2)

    def to_dict(self):
        """Return a JSON-serializable representation of the order."""
        return {
            "id": self.id,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "finish_time": self.finish_time,
            "distance": self.distance,
        }
