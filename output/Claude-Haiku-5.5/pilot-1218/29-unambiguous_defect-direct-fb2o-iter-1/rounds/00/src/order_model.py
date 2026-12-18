"""Order data model: coordinate validation, lifecycle and delivery records."""

import itertools
import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from path_planner import MAP_SIZE, manhattan, snap_to_intersection

COORD_MIN = 0
ORDER_STATUSES = ("created", "pending", "assigned", "picking_up",
                  "delivering", "completed")

logger = logging.getLogger(__name__)


def validate_point(point: Sequence[Any]) -> Tuple[int, int]:
    """Validate an ``[x, y]`` pair of integer map coordinates.

    Args:
        point: Sequence with exactly two integer coordinates.

    Returns:
        The validated ``(x, y)`` tuple.

    Raises:
        ValueError: If the sequence is malformed, not integer or out of range.
    """
    try:
        x, y = point
    except (TypeError, ValueError):
        raise ValueError("a coordinate pair must contain exactly two values")
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"coordinate {value!r} is not an integer")
        if not COORD_MIN <= value <= MAP_SIZE:
            raise ValueError(
                f"coordinate {value} is outside the range "
                f"{COORD_MIN}-{MAP_SIZE}")
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        res_pos: Restaurant intersection ``(x, y)``.
        cus_pos: Customer intersection ``(x, y)``.
        status: One of ``ORDER_STATUSES``; ``"completed"`` after delivery.
        rider_id: Id of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned, or None.
        complete_tick: Tick at which the order was delivered, or None.
        distance: Manhattan distance between restaurant and customer.
        time_taken: Ticks from creation to delivery, or None.
        efficiency: Distance covered per tick, or None until completion.
    """

    _id_counter = itertools.count(1)

    def __init__(self, res_pos: Sequence[Any], cus_pos: Sequence[Any]) -> None:
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: Restaurant coordinates ``[x, y]`` in the range 0-800.
            cus_pos: Customer coordinates ``[x, y]`` in the range 0-800.

        Raises:
            ValueError: If either coordinate pair is invalid.
        """
        res = validate_point(res_pos)
        cus = validate_point(cus_pos)
        self.id: int = next(Order._id_counter)
        self.res_pos: Tuple[int, int] = snap_to_intersection(*res)
        self.cus_pos: Tuple[int, int] = snap_to_intersection(*cus)
        self.status: str = "created"
        self.rider_id: Optional[int] = None
        self.start_time: int = globalvar.get_value("tick", 0)
        self.assigned_tick: Optional[int] = None
        self.complete_tick: Optional[int] = None
        self.distance: int = manhattan(self.res_pos, self.cus_pos)
        self.time_taken: Optional[int] = None
        self.efficiency: Optional[float] = None
        logger.debug("Order %d created: %s -> %s",
                     self.id, self.res_pos, self.cus_pos)

    def assign_to(self, rider_id: int) -> None:
        """Mark the order as assigned to the rider with ``rider_id``.

        Args:
            rider_id: Identifier of the receiving rider.
        """
        self.rider_id = rider_id
        self.status = "assigned"
        self.assigned_tick = globalvar.get_value("tick", 0)

    def set_status(self, status: str) -> None:
        """Set the lifecycle status.

        Args:
            status: A value from ``ORDER_STATUSES``.

        Raises:
            ValueError: If the status is unknown.
        """
        if status not in ORDER_STATUSES:
            raise ValueError(f"unknown order status {status!r}")
        self.status = status

    def complete(self, tick: Optional[int] = None) -> Dict[str, Any]:
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Delivery tick; defaults to the current simulated tick.

        Returns:
            The delivery record appended to ``completed_orders``.
        """
        if tick is None:
            tick = globalvar.get_value("tick", 0)
        self.status = "completed"
        self.complete_tick = tick
        self.time_taken = max(0, tick - self.start_time)
        if self.time_taken > 0:
            self.efficiency = round(self.distance / self.time_taken, 2)
        else:
            self.efficiency = float(self.distance)
        record = {
            "order_id": self.id,
            "rider_id": self.rider_id,
            "start_tick": self.start_time,
            "complete_tick": tick,
            "time_taken": self.time_taken,
            "distance": self.distance,
            "efficiency": self.efficiency,
        }
        globalvar.get_list("completed_orders").append(record)
        logger.info("Order %d completed by rider %s in %d ticks",
                    self.id, self.rider_id, self.time_taken)
        return record

    def to_list(self) -> List[int]:
        """Return the order in ``[restaurant_x, restaurant_y, customer_x, customer_y]`` form."""
        return [self.res_pos[0], self.res_pos[1],
                self.cus_pos[0], self.cus_pos[1]]

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "start_time": self.start_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "rider_id": self.rider_id,
            "efficiency": self.efficiency,
        }
