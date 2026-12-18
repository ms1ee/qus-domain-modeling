"""Order data model for the food delivery dispatch simulator.

An order is described by ``[restaurant_x, restaurant_y, customer_x,
customer_y]`` with coordinates in the range 0-800. Coordinates are snapped
to the nearest street intersection when the order is created.
"""

import logging

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


def parse_point(value, label="point"):
    """Validate a raw ``(x, y)`` pair supplied by the user.

    Args:
        value: Any two-element sequence of integers.
        label: Name used in error messages.

    Returns:
        tuple: Validated ``(x, y)`` integers.

    Raises:
        ValueError: If the value is malformed, not integer or out of range.
    """
    try:
        x, y = value
    except (TypeError, ValueError):
        raise ValueError(f"{label} position must contain exactly two integers")
    for coord in (x, y):
        if isinstance(coord, bool) or not isinstance(coord, int):
            raise ValueError(f"{label} coordinates must be integers")
    if not (config.MAP_MIN <= x <= config.MAP_MAX
            and config.MAP_MIN <= y <= config.MAP_MAX):
        raise ValueError(
            f"{label} coordinates must be within "
            f"{config.MAP_MIN}-{config.MAP_MAX}"
        )
    return (x, y)


def _next_order_id():
    """Increment and return the global order counter."""
    counter = (globalvar.get_value("order_counter") or 0) + 1
    globalvar.set_value("order_counter", counter)
    return counter


def _current_tick():
    """Return the current simulated tick."""
    return globalvar.get_value("tick") or 0


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_restaurant: Validated restaurant coordinates as entered.
        raw_customer: Validated customer coordinates as entered.
        res_pos: Restaurant location snapped to a street intersection.
        cus_pos: Customer location snapped to a street intersection.
        status: One of ``pending``, ``assigned``, ``picking_up``,
            ``delivering`` or ``completed``.
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_time: Tick at which the order was assigned, or None.
        completed_time: Tick at which delivery finished, or None.
        distance: Street distance from restaurant to customer.
        time_taken: Ticks from creation to completion, or None.
    """

    PENDING = "pending"
    ASSIGNED = "assigned"
    PICKING_UP = "picking_up"
    DELIVERING = "delivering"
    COMPLETED = "completed"

    def __init__(self, res_pos, cus_pos):
        """Create a new order from restaurant and customer positions.

        Args:
            res_pos: ``(x, y)`` restaurant position, integers in 0-800.
            cus_pos: ``(x, y)`` customer position, integers in 0-800.

        Raises:
            ValueError: If either position is invalid.
        """
        raw_res = parse_point(res_pos, "restaurant")
        raw_cus = parse_point(cus_pos, "customer")
        self.id = _next_order_id()
        self.raw_restaurant = raw_res
        self.raw_customer = raw_cus
        self.res_pos = PathPlanner.snap_to_intersection(*raw_res)
        self.cus_pos = PathPlanner.snap_to_intersection(*raw_cus)
        self.status = Order.PENDING
        self.rider_id = None
        self.start_time = _current_tick()
        self.assigned_time = None
        self.completed_time = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        self.time_taken = None
        logger.info("Order %d created: %s -> %s", self.id,
                    self.res_pos, self.cus_pos)

    def assign_to(self, rider_id):
        """Mark the order as assigned to a rider.

        The caller is responsible for appending the order to the rider's
        ``orders`` list.

        Args:
            rider_id: Identifier of the chosen rider.
        """
        self.rider_id = rider_id
        self.status = Order.ASSIGNED
        self.assigned_time = _current_tick()
        logger.info("Order %d assigned to rider %d", self.id, rider_id)

    def mark_picking_up(self):
        """Set the status to picking up (rider heading to restaurant)."""
        self.status = Order.PICKING_UP

    def mark_delivering(self):
        """Set the status to delivering (rider heading to customer)."""
        self.status = Order.DELIVERING

    def complete(self, tick=None):
        """Mark the order as delivered and record completion data.

        Args:
            tick: Completion tick. Defaults to the current simulated tick.
        """
        completed = _current_tick() if tick is None else tick
        self.status = Order.COMPLETED
        self.completed_time = completed
        self.time_taken = completed - self.start_time
        logger.info("Order %d completed in %d ticks", self.id,
                    self.time_taken)

    @property
    def efficiency(self):
        """Delivery efficiency: street distance per tick, or None."""
        if not self.time_taken:
            return None
        return round(self.distance / self.time_taken, 2)

    def to_dict(self):
        """Serialise the order to a JSON-compatible dictionary."""
        return {
            "id": self.id,
            "raw_restaurant": list(self.raw_restaurant),
            "raw_customer": list(self.raw_customer),
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "completed_time": self.completed_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }

    @classmethod
    def from_dict(cls, data):
        """Rebuild an order from :meth:`to_dict` output without new IDs.

        Args:
            data: Dictionary produced by :meth:`to_dict`.

        Returns:
            Order: Restored order object.

        Raises:
            KeyError, TypeError, ValueError: If the data is malformed.
        """
        obj = cls.__new__(cls)
        obj.id = int(data["id"])
        obj.raw_restaurant = tuple(data["raw_restaurant"])
        obj.raw_customer = tuple(data["raw_customer"])
        obj.res_pos = tuple(data["res_pos"])
        obj.cus_pos = tuple(data["cus_pos"])
        obj.status = data["status"]
        obj.rider_id = data["rider_id"]
        obj.start_time = data["start_time"]
        obj.assigned_time = data["assigned_time"]
        obj.completed_time = data["completed_time"]
        obj.distance = data["distance"]
        obj.time_taken = data["time_taken"]
        return obj

    def __repr__(self):
        return (f"Order(id={self.id}, status={self.status}, "
                f"res={self.res_pos}, cus={self.cus_pos})")
