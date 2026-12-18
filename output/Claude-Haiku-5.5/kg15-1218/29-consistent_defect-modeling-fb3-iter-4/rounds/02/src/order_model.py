"""Order data model for the food delivery dispatch simulator.

An order holds the restaurant and customer locations (snapped to the top-left
corner of their grid cell), its lifecycle status and delivery statistics.
"""

import itertools
import logging

import globalvar

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"
ACTIVE_STATUSES = (STATUS_ASSIGNED, STATUS_PICKING_UP, STATUS_DELIVERING)

_order_ids = itertools.count(1)


class Pos(tuple):
    """An ``(x, y)`` coordinate that compares equal to tuples and lists.

    It hashes like a plain tuple, so it can still be used in sets and dicts.
    """

    __slots__ = ()

    def __eq__(self, other):
        if isinstance(other, (list, tuple)):
            return tuple(self) == tuple(other)
        return NotImplemented

    def __ne__(self, other):
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        return not result

    __hash__ = tuple.__hash__


def snap_to_cell(value):
    """Convert a raw coordinate to the top-left corner of its grid cell.

    Values are clamped to the map range ``[0, MAP_SIZE]`` first.

    Args:
        value: Raw coordinate (int-convertible).

    Returns:
        int: The grid line coordinate (a multiple of ``CELL_SIZE``).
    """
    v = int(value)
    v = max(0, min(v, MAP_SIZE))
    return (v // CELL_SIZE) * CELL_SIZE


def _current_tick():
    """Return the simulated time stored in the global variable store."""
    tick = globalvar.get_value("current_tick")
    return int(tick) if tick is not None else 0


class Order:
    """A food delivery order.

    Attributes:
        id (int): Unique, auto-incremented order identifier.
        restaurant_x, restaurant_y (int): Snapped pickup coordinates.
        customer_x, customer_y (int): Snapped delivery coordinates.
        status (str): One of ``pending``, ``assigned``, ``picking_up``,
            ``delivering`` or ``completed``.
        rider_id (int | None): Identifier of the assigned rider.
        start_time (int): Tick at which the order was created.
        assigned_time (int | None): Tick at which a rider was assigned.
        pickup_time (int | None): Tick at which the rider reached the restaurant.
        completion_time (int | None): Tick at which the order was delivered.
        distance (float): Street (Manhattan) distance restaurant -> customer.
        time_taken (int): Ticks between creation and completion.
        efficiency (float): Distance covered per tick (0.0 if not completed).
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` of the restaurant.
            cus_pos: ``(x, y)`` of the customer.
        """
        rx, ry = res_pos
        cx, cy = cus_pos
        self.id = next(_order_ids)
        self.restaurant_x = snap_to_cell(rx)
        self.restaurant_y = snap_to_cell(ry)
        self.customer_x = snap_to_cell(cx)
        self.customer_y = snap_to_cell(cy)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_time = _current_tick()
        self.assigned_time = None
        self.pickup_time = None
        self.completion_time = None
        self.distance = float(
            abs(self.customer_x - self.restaurant_x)
            + abs(self.customer_y - self.restaurant_y)
        )
        self.time_taken = 0
        self.efficiency = 0.0

    @property
    def restaurant_pos(self):
        """Return the restaurant location as a ``Pos``."""
        return Pos((self.restaurant_x, self.restaurant_y))

    @property
    def customer_pos(self):
        """Return the customer location as a ``Pos``."""
        return Pos((self.customer_x, self.customer_y))

    @property
    def is_active(self):
        """Return True while the order is assigned but not yet completed."""
        return self.status in ACTIVE_STATUSES

    def assign_to(self, rider_id):
        """Assign this order to the rider with the given identifier.

        Args:
            rider_id (int): Identifier of the rider receiving the order.

        Raises:
            ValueError: If the order is not pending.
        """
        if self.status != STATUS_PENDING:
            raise ValueError(
                f"order #{self.id} cannot be assigned from status '{self.status}'"
            )
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assigned_time = _current_tick()
        logger.info("Order %s assigned to rider %s", self.id, rider_id)

    def mark_picking_up(self):
        """Mark the order as being picked up by its rider."""
        self.status = STATUS_PICKING_UP

    def mark_picked_up(self, tick):
        """Mark the food as collected at the restaurant.

        Args:
            tick (int): Simulated time of the pickup.
        """
        self.status = STATUS_DELIVERING
        self.pickup_time = tick

    def complete(self, tick):
        """Mark the order as delivered and record delivery statistics.

        Args:
            tick (int): Simulated time of the delivery.
        """
        self.status = STATUS_COMPLETED
        self.completion_time = tick
        self.time_taken = max(0, tick - self.start_time)
        self.efficiency = (
            round(self.distance / self.time_taken, 3) if self.time_taken else 0.0
        )
        logger.info("Order %s completed at tick %s", self.id, tick)

    def to_dict(self):
        """Return a JSON-serialisable dictionary describing the order."""
        return {
            "id": self.id,
            "restaurant": [self.restaurant_x, self.restaurant_y],
            "customer": [self.customer_x, self.customer_y],
            "status": self.status,
            "rider_id": self.rider_id,
            "start_time": self.start_time,
            "assigned_time": self.assigned_time,
            "pickup_time": self.pickup_time,
            "completion_time": self.completion_time,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
