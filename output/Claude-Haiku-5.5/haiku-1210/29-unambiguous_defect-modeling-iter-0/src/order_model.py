"""Order data model with coordinate normalization and lifecycle tracking."""

import itertools
import logging

import globalvar
from grid_map import GridMap

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

MAP_LIMIT = 800

_ORDER_IDS = itertools.count(1)
_GRID = GridMap()


def _to_point(value, label):
    """Validate a raw coordinate pair.

    Args:
        value (sequence): Two integer coordinates.
        label (str): Name used in error messages.

    Returns:
        tuple[int, int]: The validated coordinate pair.

    Raises:
        ValueError: If the value is malformed or out of range.
    """
    try:
        x, y = value
    except (TypeError, ValueError):
        raise ValueError("%s must be a pair of coordinates" % label)
    for component in (x, y):
        if not isinstance(component, int) or isinstance(component, bool):
            raise ValueError("%s coordinates must be integers" % label)
        if not 0 <= component <= MAP_LIMIT:
            raise ValueError("%s coordinate %d out of range 0-%d"
                             % (label, component, MAP_LIMIT))
    return x, y


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id (int): Unique order identifier.
        raw_res_pos (tuple[int, int]): Restaurant coordinates as entered.
        raw_cus_pos (tuple[int, int]): Customer coordinates as entered.
        res_pos (tuple[int, int]): Restaurant grid cell center.
        cus_pos (tuple[int, int]): Customer grid cell center.
        status (str): Lifecycle status, e.g. "pending" or "completed".
        rider_id (int | None): Assigned rider identifier.
        start_time (int): Tick at which the order was created.
        completion_time (int | None): Tick of delivery completion.
        distance (int): Units travelled by the rider for this order.
        time_taken (int | None): Ticks from creation to completion.
        settled (bool): Whether the delivery fee has been credited.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order and snap its coordinates to grid cell centers.

        Args:
            res_pos (tuple[int, int]): Restaurant (x, y) in range 0-800.
            cus_pos (tuple[int, int]): Customer (x, y) in range 0-800.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        self.id = next(_ORDER_IDS)
        self.raw_res_pos = _to_point(res_pos, "Restaurant")
        self.raw_cus_pos = _to_point(cus_pos, "Customer")
        self.res_pos = _GRID.snap_to_center(*self.raw_res_pos)
        self.cus_pos = _GRID.snap_to_center(*self.raw_cus_pos)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = int(globalvar.get_value("tick") or 0)
        self.completion_time = None
        self.distance = 0
        self.time_taken = None
        self.settled = False

    @property
    def restaurant_x(self):
        """int: Restaurant grid center X."""
        return self.res_pos[0]

    @property
    def restaurant_y(self):
        """int: Restaurant grid center Y."""
        return self.res_pos[1]

    @property
    def customer_x(self):
        """int: Customer grid center X."""
        return self.cus_pos[0]

    @property
    def customer_y(self):
        """int: Customer grid center Y."""
        return self.cus_pos[1]

    @property
    def is_completed(self):
        """bool: True once the order has been delivered."""
        return self.status == STATUS_COMPLETED

    def assign_to(self, rider_id):
        """Record the rider assigned to this order.

        Args:
            rider_id (int): Identifier of the assigned rider.

        Returns:
            None
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED

    def complete(self, tick):
        """Mark the order as delivered and compute efficiency metrics.

        Args:
            tick (int): Simulation tick of the delivery.

        Returns:
            None
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        self.time_taken = tick - self.start_time

    def to_dict(self):
        """Serialize the order for persistence.

        Returns:
            dict: JSON-serializable representation of the order.
        """
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
        }
