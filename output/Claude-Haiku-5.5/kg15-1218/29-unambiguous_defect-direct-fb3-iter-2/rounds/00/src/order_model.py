"""Order data model: coordinates, lifecycle state and delivery statistics."""

import itertools
import logging

import config
import globalvar
import grid

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ID_SEQUENCE = itertools.count(1)


def _now():
    """Return the current simulated tick (0 when the clock is unset)."""
    return globalvar.get_value("tick") or 0


def _validate_point(point):
    """Validate a ``(x, y)`` pair of integers within the map bounds.

    Args:
        point: Two-element sequence of integers.

    Returns:
        tuple[int, int]: Validated coordinates.

    Raises:
        ValueError: If the pair is malformed or out of range.
    """
    if len(point) != 2:
        raise ValueError("a coordinate pair must contain exactly two values")
    x, y = point
    for value in (x, y):
        if not grid.is_valid_coordinate(value):
            raise ValueError(
                f"coordinate {value} is outside the range 0-{grid.MAP_SIZE}")
    return int(x), int(y)


def _find_rider(rider_id):
    """Return the rider with ``rider_id`` from the global roster, or None."""
    for rider in globalvar.get_value("riders") or []:
        if rider.rider_id == rider_id:
            return rider
    return None


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order identifier.
        raw_res_pos, raw_cus_pos: Coordinates as entered by the user.
        res_pos, cus_pos: Grid cell center points of restaurant and customer.
        res_node, cus_node: Street intersections used for routing.
        distance: Street distance between the restaurant and the customer.
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Assigned rider identifier or None.
        start_tick, assign_tick, complete_tick: Simulated times.
        efficiency: Distance per tick of elapsed time after completion.
    """

    def __init__(self, res_pos, cus_pos):
        """Create an order from restaurant and customer coordinates.

        Args:
            res_pos: ``(x, y)`` restaurant coordinates in 0-800.
            cus_pos: ``(x, y)`` customer coordinates in 0-800.

        Raises:
            ValueError: If coordinates are malformed or out of range.
        """
        res_x, res_y = _validate_point(res_pos)
        cus_x, cus_y = _validate_point(cus_pos)
        self.id = next(_ID_SEQUENCE)
        self.raw_res_pos = (res_x, res_y)
        self.raw_cus_pos = (cus_x, cus_y)
        self.res_pos = grid.cell_center_point(res_x, res_y)
        self.cus_pos = grid.cell_center_point(cus_x, cus_y)
        self.res_node = grid.node_point(res_x, res_y)
        self.cus_node = grid.node_point(cus_x, cus_y)
        self.distance = grid.manhattan(self.res_node, self.cus_node)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_tick = _now()
        self.assign_tick = None
        self.complete_tick = None
        self.efficiency = None

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to the rider's list.

        Args:
            rider_id: Identifier of an existing rider.

        Raises:
            ValueError: If the order is not pending or the rider is unknown.
        """
        if self.status != STATUS_PENDING:
            raise ValueError(f"order #{self.id} is already {self.status}")
        rider = _find_rider(rider_id)
        if rider is None:
            raise ValueError(f"rider #{rider_id} does not exist")
        rider.orders.append(self)
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assign_tick = _now()
        logger.info("Order #%d assigned to rider #%d", self.id, rider_id)

    def set_status(self, status):
        """Update the lifecycle status (used by the rider state machine).

        Args:
            status: New status string.
        """
        self.status = status

    def complete(self, tick=None):
        """Mark the order as delivered, record statistics and credit the fee.

        Args:
            tick: Completion tick; defaults to the current simulated time.
        """
        if self.status == STATUS_COMPLETED:
            return
        now = _now() if tick is None else tick
        self.complete_tick = now
        self.status = STATUS_COMPLETED
        elapsed = max(1, now - self.start_tick)
        self.efficiency = round(self.distance / elapsed, 2)
        fee = int(config.CONFIG["delivery_fee"])
        globalvar.set_value("funds", (globalvar.get_value("funds") or 0) + fee)
        logger.info("Order #%d completed at tick %d (efficiency %.2f)",
                    self.id, now, self.efficiency)

    def elapsed_ticks(self):
        """Return ticks from creation to completion, or None if unfinished."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    def to_dict(self):
        """Return a JSON-serializable description of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "distance": self.distance,
            "status": self.status,
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assign_tick": self.assign_tick,
            "complete_tick": self.complete_tick,
            "efficiency": self.efficiency,
        }
