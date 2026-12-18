"""Order data model: coordinate normalisation, lifecycle and metrics."""

import logging

import config
import globalvar

logger = logging.getLogger(__name__)

STATUS_CREATED = "created"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
STATUS_REJECTED = "rejected"


def snap_coordinate(value):
    """Snap a 0-800 coordinate to the nearest multiple of 100.

    Args:
        value: Integer coordinate; out-of-range values are clamped.

    Returns:
        int: The nearest grid line / intersection coordinate.
    """
    value = min(max(int(value), 0), config.MAP_SIZE)
    snapped = ((value + config.CELL_SIZE // 2) // config.CELL_SIZE) * config.CELL_SIZE
    return min(snapped, config.MAP_SIZE)


def _to_point(point, name):
    """Validate and convert a 2-element point to a tuple of ints."""
    try:
        x, y = point
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{name} must contain exactly two coordinates") from exc
    for value in (x, y):
        if isinstance(value, bool) or not isinstance(value, int):
            raise ValueError(f"{name} coordinates must be integers")
    return x, y


def _next_order_id():
    """Issue the next unique order id."""
    value = globalvar.get_value("order_id_counter", 0) + 1
    globalvar.set_value("order_id_counter", value)
    return value


class Order:
    """A food delivery order from restaurant to customer.

    Attributes:
        id: Unique order id (auto-incremented).
        raw_res: Restaurant coordinates as entered by the user.
        raw_cus: Customer coordinates as entered by the user.
        res_pos: Restaurant grid intersection (snapped).
        cus_pos: Customer grid intersection (snapped).
        status: One of created, assigned, picking_up, delivering,
            completed, rejected.
        rider_id: Id of the assigned rider, or None.
        start_time: Tick at which the order was created.
        assigned_time: Tick at which a rider was assigned, or None.
        complete_time: Tick of delivery, or None.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: (x, y) restaurant position, range 0-800.
            cus_pos: (x, y) customer position, range 0-800.

        Raises:
            ValueError: If the positions are malformed.
        """
        self.raw_res = _to_point(res_pos, "restaurant")
        self.raw_cus = _to_point(cus_pos, "customer")
        self.id = _next_order_id()
        self.res_pos = (snap_coordinate(self.raw_res[0]),
                        snap_coordinate(self.raw_res[1]))
        self.cus_pos = (snap_coordinate(self.raw_cus[0]),
                        snap_coordinate(self.raw_cus[1]))
        self.status = STATUS_CREATED
        self.rider_id = None
        self.start_time = globalvar.get_value("tick", 0)
        self.assigned_time = None
        self.complete_time = None

    def assign_to(self, rider_id):
        """Mark the order as assigned to the rider with ``rider_id``.

        The caller is responsible for appending the order to
        ``rider.orders``.

        Args:
            rider_id: Identifier of the chosen rider.
        """
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_time = globalvar.get_value("tick", 0)

    def complete(self, time):
        """Mark the order as delivered at tick ``time``.

        Args:
            time: Simulation tick of delivery.
        """
        self.status = STATUS_COMPLETED
        self.complete_time = time

    @property
    def distance(self):
        """Manhattan distance between restaurant and customer."""
        return (abs(self.res_pos[0] - self.cus_pos[0])
                + abs(self.res_pos[1] - self.cus_pos[1]))

    @property
    def duration(self):
        """Ticks from creation to delivery, or None if not delivered."""
        if self.complete_time is None:
            return None
        return self.complete_time - self.start_time

    @property
    def efficiency(self):
        """Delivered distance per tick, or None if not delivered."""
        if self.duration is None:
            return None
        return round(self.distance / max(self.duration, 1), 2)

    def to_dict(self):
        """Return a JSON-serialisable representation."""
        return {
            "id": self.id,
            "status": self.status,
            "raw_restaurant": list(self.raw_res),
            "raw_customer": list(self.raw_cus),
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "complete_time": self.complete_time,
            "distance": self.distance,
            "duration": self.duration,
            "efficiency": self.efficiency,
        }

    def __repr__(self):
        return f"Order(id={self.id}, status={self.status})"
