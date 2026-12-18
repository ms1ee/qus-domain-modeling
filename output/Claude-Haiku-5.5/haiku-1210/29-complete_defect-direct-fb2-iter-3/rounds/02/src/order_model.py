"""Order data model.

An order is described by the restaurant (pickup) and customer (drop-off)
locations. User inputs are integer coordinates in the range 0-800 and are
converted to the centres of their grid cells.
"""

import logging

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"


def _current_tick() -> int:
    """Return the current simulated tick."""
    return globalvar.get_value("tick", 0)


def validate_point(point) -> tuple:
    """Validate an ``(x, y)`` input pair.

    Args:
        point: Sequence of two integers.

    Returns:
        Tuple ``(x, y)`` of ints.

    Raises:
        ValueError: If the length is wrong or a value is outside 0-800.
        TypeError: If a value is not an integer.
    """
    if len(point) != 2:
        raise ValueError("a coordinate pair must contain exactly two values")
    result = []
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise TypeError(f"coordinate {value!r} is not an integer")
        if not config.COORD_MIN <= value <= config.COORD_MAX:
            raise ValueError(
                f"coordinate {value} is out of range "
                f"{config.COORD_MIN}-{config.COORD_MAX}"
            )
        result.append(value)
    return result[0], result[1]


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order number (auto-incremented).
        raw_restaurant: Restaurant coordinates as entered by the user.
        raw_customer: Customer coordinates as entered by the user.
        restaurant: Restaurant grid-cell centre ``(x, y)``.
        customer: Customer grid-cell centre ``(x, y)``.
        distance: Manhattan distance between restaurant and customer.
        status: One of pending, assigned, picking_up, delivering,
            completed.
        rider_id: ID of the assigned rider, or None.
        start_tick: Tick at which the order was created.
        assigned_tick: Tick at which the order was assigned.
        pickup_tick: Tick at which the rider reached the restaurant.
        completed_tick: Tick at which the order was delivered.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant location, integers 0-800.
            cus_pos: ``(x, y)`` customer location, integers 0-800.

        Raises:
            ValueError: If a coordinate is out of range.
            TypeError: If a coordinate is not an integer.
        """
        self.raw_restaurant = validate_point(res_pos)
        self.raw_customer = validate_point(cus_pos)
        counter = globalvar.get_value("order_counter", 0) + 1
        globalvar.set_value("order_counter", counter)
        self.id = counter
        self.restaurant = PathPlanner.snap_to_node(*self.raw_restaurant)
        self.customer = PathPlanner.snap_to_node(*self.raw_customer)
        self.distance = PathPlanner.manhattan(self.restaurant, self.customer)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_tick = _current_tick()
        self.assigned_tick = None
        self.pickup_tick = None
        self.completed_tick = None

    @property
    def time_taken(self):
        """Ticks from creation to delivery, or None if not completed."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.start_tick

    @property
    def efficiency(self):
        """Delivery efficiency: distance units per tick, or None."""
        taken = self.time_taken
        if not taken:
            return None
        return round(self.distance / taken, 2)

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: ID of the target rider.

        Raises:
            ValueError: If the order is already completed.
            LookupError: If no rider with ``rider_id`` exists.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"order {self.id} is already completed")
        riders = globalvar.get_value("riders", []) or []
        rider = next((r for r in riders if r.rider_id == rider_id), None)
        if rider is None:
            raise LookupError(f"rider {rider_id} does not exist")
        if self not in rider.orders:
            rider.orders.append(self)
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_tick = _current_tick()
        logger.info("order %s assigned to rider %s", self.id, rider_id)

    def mark_picked_up(self, tick: int) -> None:
        """Record that the rider has collected the order at the restaurant.

        Args:
            tick: Current simulated tick.
        """
        self.pickup_tick = tick
        self.status = STATUS_DELIVERING

    def complete(self, tick: int) -> None:
        """Mark the order as delivered.

        Args:
            tick: Current simulated tick.
        """
        self.completed_tick = tick
        self.status = STATUS_COMPLETED

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "raw_restaurant": list(self.raw_restaurant),
            "raw_customer": list(self.raw_customer),
            "restaurant": list(self.restaurant),
            "customer": list(self.customer),
            "distance": self.distance,
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assigned_tick": self.assigned_tick,
            "pickup_tick": self.pickup_tick,
            "completed_tick": self.completed_tick,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
