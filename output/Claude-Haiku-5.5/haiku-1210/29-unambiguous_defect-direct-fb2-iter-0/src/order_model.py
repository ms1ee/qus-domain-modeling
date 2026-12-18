"""Order data model: coordinate validation/snapping and order lifecycle."""

import itertools
import logging

import globalvar

logger = logging.getLogger(__name__)

MAP_SIZE = 800
GRID_CELL = 100

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKING_UP = "picking_up"
STATUS_DELIVERING = "delivering"
STATUS_COMPLETED = "completed"

_ORDER_IDS = itertools.count(1)


def validate_coordinate(value):
    """Validate a raw coordinate and return it as an int.

    Args:
        value: Raw value (int, or numeric string / integral float).

    Returns:
        Integer coordinate within 0-800.

    Raises:
        ValueError: If the value is not an integer or is out of range.
    """
    if isinstance(value, bool):
        raise ValueError("coordinate must be an integer")
    if isinstance(value, float) and not value.is_integer():
        raise ValueError(f"coordinate {value!r} is not an integer")
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise ValueError(f"coordinate {value!r} is not an integer") from None
    if not 0 <= number <= MAP_SIZE:
        raise ValueError(f"coordinate {number} out of range 0-{MAP_SIZE}")
    return number


def snap_coordinate(value):
    """Snap a validated coordinate to the nearest grid line (multiple of 100).

    Restaurant and customer locations are the grid intersections, so input
    coordinates are adjusted to the nearest multiple of 100.

    Args:
        value: Raw coordinate.

    Returns:
        Snapped integer coordinate in 0-800.
    """
    number = validate_coordinate(value)
    snapped = ((number + GRID_CELL // 2) // GRID_CELL) * GRID_CELL
    return min(snapped, MAP_SIZE)


def snap_point(point):
    """Snap an (x, y) pair to the nearest grid intersection.

    Args:
        point: Sequence of two raw coordinates.

    Returns:
        Tuple (x, y) of snapped integers.
    """
    x, y = point
    return snap_coordinate(x), snap_coordinate(y)


def grid_cell_center(x, y):
    """Return the centre of the 100x100 grid cell containing (x, y).

    Uses center = (coord // 100) * 100 + 50, with the last cell clamped
    so that coordinate 800 maps into cell 7.

    Args:
        x, y: Coordinates in 0-800.

    Returns:
        Tuple (center_x, center_y).
    """
    cell_x = min(x // GRID_CELL, 7)
    cell_y = min(y // GRID_CELL, 7)
    return cell_x * GRID_CELL + 50, cell_y * GRID_CELL + 50


class Order:
    """A food delivery order from a restaurant to a customer.

    Attributes:
        id: Unique order number.
        res_pos: Snapped restaurant location (x, y).
        cus_pos: Snapped customer location (x, y).
        status: One of pending, assigned, picking_up, delivering, completed.
        rider_id: Assigned rider id or None.
        start_tick, assign_tick, pickup_tick, complete_tick: Timestamps.
        settled: True once the delivery fee has been credited.
    """

    def __init__(self, res_pos, cus_pos, start_tick=0):
        """Create an order from raw restaurant and customer coordinates.

        Args:
            res_pos: (x, y) restaurant input in 0-800.
            cus_pos: (x, y) customer input in 0-800.
            start_tick: Simulated time of creation.
        """
        self.id = next(_ORDER_IDS)
        self.res_pos = snap_point(res_pos)
        self.cus_pos = snap_point(cus_pos)
        self.status = STATUS_PENDING
        self.rider_id = None
        self.start_tick = int(start_tick)
        self.assign_tick = None
        self.pickup_tick = None
        self.complete_tick = None
        self.settled = False

    def assign_to(self, rider_id):
        """Assign this order to a rider by appending it to rider.orders.

        The rider is looked up in the global rider list. If the rider is not
        registered there, the assignment is still recorded on the order (the
        caller is responsible for appending it to the rider's order list).

        Args:
            rider_id: Identifier of the rider.

        Raises:
            ValueError: If the order is already completed.
        """
        if self.status == STATUS_COMPLETED:
            raise ValueError(f"order {self.id} is already completed")
        riders = globalvar.get_value("riders", []) or []
        target = next((r for r in riders if r.rider_id == rider_id), None)
        if target is not None:
            if self not in target.orders:
                target.orders.append(self)
        else:
            logger.warning("rider %s not registered; assignment recorded "
                           "on order %d only", rider_id, self.id)
        self.rider_id = rider_id
        self.status = STATUS_ASSIGNED
        self.assign_tick = globalvar.get_value("tick", 0)

    def mark_picking_up(self, tick):
        """Record that the rider has started heading to the restaurant."""
        self.status = STATUS_PICKING_UP

    def mark_delivering(self, tick):
        """Record that the food has been picked up and is being delivered."""
        self.status = STATUS_DELIVERING
        self.pickup_tick = int(tick)

    def mark_completed(self, tick):
        """Record delivery completion."""
        self.status = STATUS_COMPLETED
        self.complete_tick = int(tick)

    def distance(self):
        """Return the Manhattan distance between restaurant and customer."""
        return (abs(self.res_pos[0] - self.cus_pos[0])
                + abs(self.res_pos[1] - self.cus_pos[1]))

    def time_taken(self):
        """Return ticks from creation to completion, or None if unfinished."""
        if self.complete_tick is None:
            return None
        return self.complete_tick - self.start_tick

    def efficiency(self):
        """Return delivery efficiency (distance units per tick) or None."""
        taken = self.time_taken()
        if taken is None:
            return None
        return round(self.distance() / max(taken, 1), 3)

    def to_dict(self):
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "status": self.status,
            "res_pos": list(self.res_pos),
            "cus_pos": list(self.cus_pos),
            "rider_id": self.rider_id,
            "start_tick": self.start_tick,
            "assign_tick": self.assign_tick,
            "pickup_tick": self.pickup_tick,
            "complete_tick": self.complete_tick,
            "distance": self.distance(),
            "time_taken": self.time_taken(),
            "efficiency": self.efficiency(),
        }

    def __repr__(self):
        return (f"Order(id={self.id}, res={self.res_pos}, cus={self.cus_pos}, "
                f"status={self.status})")
