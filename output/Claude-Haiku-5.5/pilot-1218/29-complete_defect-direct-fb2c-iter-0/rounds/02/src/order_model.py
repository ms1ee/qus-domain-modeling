"""Order data model: coordinates, lifecycle and completion records."""

import logging

import globalvar
from path_planner import manhattan, to_grid_point, validate_coordinate
from rider import find_rider

logger = logging.getLogger(__name__)

ORDER_HISTORY_LIMIT = 1000


def _next_order_id():
    """Return the next unique order identifier."""
    counter = globalvar.get_value("order_counter", 0) + 1
    globalvar.set_value("order_counter", counter)
    return counter


def parse_point(point):
    """Validate an ``(x, y)`` pair of map coordinates.

    Args:
        point (sequence): Two integer coordinates in the range 0-800.

    Returns:
        tuple[int, int]: The validated raw coordinates.

    Raises:
        ValueError: If the sequence is malformed or a coordinate is out of range.
        TypeError: If a coordinate is not an integer.
    """
    try:
        x, y = point
    except (TypeError, ValueError) as exc:
        raise ValueError("a location must be an (x, y) pair") from exc
    return validate_coordinate(x), validate_coordinate(y)


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id (int): Unique order identifier.
        raw_res_pos, raw_cus_pos (tuple[int, int]): Coordinates as entered.
        res_pos, cus_pos (tuple[int, int]): Grid cell-center coordinates.
        status (str): "pending", "assigned", "picking_up", "delivering" or "completed".
        rider_id (int | None): Assigned rider.
        start_tick (int): Tick at which the order was created.
        complete_tick (int | None): Tick at which delivery finished.
        time_taken (int | None): Ticks from creation to delivery.
        distance (int): Planned Manhattan distance between restaurant and customer.
        distance_travelled (int): Units actually moved by the rider for this order.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and register it in the global order list.

        Args:
            res_pos (sequence[int, int]): Restaurant coordinates (0-800).
            cus_pos (sequence[int, int]): Customer coordinates (0-800).

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        self.raw_res_pos = parse_point(res_pos)
        self.raw_cus_pos = parse_point(cus_pos)
        self.res_pos = to_grid_point(*self.raw_res_pos)
        self.cus_pos = to_grid_point(*self.raw_cus_pos)
        self.id = _next_order_id()
        self.status = "pending"
        self.rider_id = None
        self.start_tick = globalvar.get_value("tick", 0)
        self.complete_tick = None
        self.time_taken = None
        self.distance = manhattan(self.res_pos, self.cus_pos)
        self.distance_travelled = 0
        globalvar.get_value("orders").append(self)
        logger.debug("Order %s created", self.id)

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to ``rider.orders``.

        Appending notifies the rider, which accepts the order and updates its
        state (Idle -> Picking Up when idle).

        Args:
            rider_id (int): Identifier of the target rider.

        Raises:
            ValueError: If the rider does not exist or the order is completed.
        """
        rider = find_rider(rider_id)
        if rider is None:
            raise ValueError(f"rider {rider_id} does not exist")
        if self.status == "completed":
            raise ValueError(f"order {self.id} is already completed")
        if self in rider.orders:
            return
        self.rider_id = rider.rider_id
        self.status = "assigned"
        rider.orders.append(self)

    def mark_completed(self, tick):
        """Record completion, remove the order from the active list and archive it.

        Args:
            tick (int): Simulated tick at which delivery finished.
        """
        self.status = "completed"
        self.complete_tick = tick
        self.time_taken = tick - self.start_tick
        self.unregister()
        history = globalvar.get_value("order_history")
        history.append(self.to_dict())
        if len(history) > ORDER_HISTORY_LIMIT:
            del history[: len(history) - ORDER_HISTORY_LIMIT]

    def unregister(self):
        """Remove this order from the global active order list, if present."""
        orders = globalvar.get_value("orders")
        if self in orders:
            orders.remove(self)

    def to_dict(self):
        """Return a JSON-serialisable summary of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "rider_id": self.rider_id,
            "restaurant": list(self.raw_res_pos),
            "customer": list(self.raw_cus_pos),
            "restaurant_cell": list(self.res_pos),
            "customer_cell": list(self.cus_pos),
            "start_tick": self.start_tick,
            "complete_tick": self.complete_tick,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "distance_travelled": self.distance_travelled,
        }
