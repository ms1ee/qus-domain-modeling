"""Order data model: validation, grid snapping, and lifecycle."""

import globalvar
from path_planner import PathPlanner

INPUT_MIN = 0
INPUT_MAX = 1000


def validate_point(point):
    """Validate an ``(x, y)`` input pair.

    Args:
        point: Sequence of two integers.

    Returns:
        Tuple ``(x, y)``.

    Raises:
        ValueError: If the pair is malformed, not integer, or out of range.
    """
    if not isinstance(point, (list, tuple)) or len(point) != 2:
        raise ValueError("coordinate must be a pair (x, y)")
    for value in point:
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError("coordinates must be integers")
        if not INPUT_MIN <= value <= INPUT_MAX:
            raise ValueError(f"coordinate {value} out of range 0-1000")
    return (point[0], point[1])


def _current_tick():
    tick = globalvar.get_value("tick")
    return tick if isinstance(tick, int) else 0


def _next_order_id():
    counter = (globalvar.get_value("order_counter") or 0) + 1
    globalvar.set_value("order_counter", counter)
    return counter


class Order:
    """A food delivery order from a restaurant to a customer.

    Raw input coordinates are kept in ``raw_res``/``raw_cus``. The snapped
    grid positions ``res_pos``/``cus_pos`` are the top-left corners of the
    grid cells containing the input points. These are the street intersections
    used for routing.

    Attributes:
        id: Unique order number.
        status: "pending", "assigned", "delivering", or "completed".
        rider_id: ID of the assigned rider, or None.
        start_time: Tick at which the order was created.
        complete_time: Tick of delivery, or None.
        time_taken: Ticks from creation to delivery, or None.
        distance: Manhattan distance between restaurant and customer.
        efficiency: distance / time_taken (units per tick), or None.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant location, 0-1000 integers.
            cus_pos: ``(x, y)`` customer location, 0-1000 integers.

        Raises:
            ValueError: If coordinates are invalid.
        """
        self.raw_res = validate_point(res_pos)
        self.raw_cus = validate_point(cus_pos)
        self.id = _next_order_id()
        self.res_pos = PathPlanner.snap(*self.raw_res)
        self.cus_pos = PathPlanner.snap(*self.raw_cus)
        self.status = "pending"
        self.rider_id = None
        self.start_time = _current_tick()
        self.complete_time = None
        self.time_taken = None
        self.distance = PathPlanner.manhattan(self.res_pos, self.cus_pos)
        self.efficiency = None

    def assign_to(self, rider_id):
        """Assign this order to the rider with the given ID.

        The order is appended to the rider's order list and the rider's state
        is updated.

        Args:
            rider_id: ID of an existing rider.

        Returns:
            The ``Rider`` that accepted the order.

        Raises:
            ValueError: If the order is not pending or the rider does not exist.
        """
        if self.status != "pending":
            raise ValueError(f"order {self.id} is already {self.status}")
        for rider in globalvar.get_value("riders") or []:
            if rider.rider_id == rider_id:
                rider.accept_order(self)
                return rider
        raise ValueError(f"rider {rider_id} does not exist")

    def complete(self, tick):
        """Mark the order as delivered and record efficiency data.

        Args:
            tick: Simulation tick of delivery.
        """
        self.status = "completed"
        self.complete_time = tick
        self.time_taken = max(0, tick - self.start_time)
        duration = max(1, self.time_taken)
        self.efficiency = round(self.distance / duration, 2)

    def to_dict(self):
        """Return a JSON-serialisable dictionary of this order."""
        return dict(self.__dict__)

    @classmethod
    def from_dict(cls, data):
        """Rebuild an order from a dictionary produced by ``to_dict``."""
        order = cls.__new__(cls)
        order.__dict__.update(data)
        for key in ("raw_res", "raw_cus", "res_pos", "cus_pos"):
            value = getattr(order, key)
            if isinstance(value, list):
                setattr(order, key, tuple(value))
        return order
