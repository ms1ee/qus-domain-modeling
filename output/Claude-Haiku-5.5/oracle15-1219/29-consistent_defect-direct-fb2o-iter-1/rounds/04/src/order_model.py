"""Order data model.

An order is described by a restaurant point and a customer point. Input
coordinates are snapped to the top-left corner of their grid cell, so every
location lies on a street intersection.
"""

import logging
from typing import Any, Dict, Optional

import globalvar

logger = logging.getLogger("dispatch.order")

MAP_SIZE = 800
GRID_CELL = 100

STATUS_PENDING = "pending"
STATUS_ASSIGNED = "assigned"
STATUS_PICKED_UP = "picked_up"
STATUS_COMPLETED = "completed"
ACTIVE_STATUSES = (STATUS_PENDING, STATUS_ASSIGNED, STATUS_PICKED_UP)


def snap_to_grid(value: int) -> int:
    """Return the top-left corner of the grid cell containing ``value``.

    The value is clamped to the map range 0-800 first.

    Args:
        value: Raw coordinate.

    Returns:
        Integer multiple of 100 in the range 0-800.
    """
    clamped = min(max(int(value), 0), MAP_SIZE)
    return (clamped // GRID_CELL) * GRID_CELL


def cell_center(value: int) -> int:
    """Return the centre coordinate of the grid cell containing ``value``.

    Implements ``center = (grid_x // 100) * 100 + 50`` with clamping so the
    last cell is used for coordinates at the map edge.

    Args:
        value: Raw coordinate.

    Returns:
        Centre coordinate of the containing cell.
    """
    clamped = min(max(int(value), 0), MAP_SIZE - 1)
    return (clamped // GRID_CELL) * GRID_CELL + GRID_CELL // 2


def _next_order_id() -> int:
    """Issue the next unique order ID."""
    next_id = int(globalvar.get_value("order_id_counter", 0)) + 1
    globalvar.set_value("order_id_counter", next_id)
    return next_id


def _current_tick() -> int:
    """Return the simulated time."""
    return int(globalvar.get_value("tick", 0))


class Order:
    """A food delivery order.

    Attributes:
        id: Unique order number.
        raw_restaurant, raw_customer: Coordinates as entered by the user.
        res_pos: Restaurant grid point (x, y).
        cus_pos: Customer grid point (x, y).
        status: "pending", "assigned", "picked_up" or "completed".
        rider_id: Assigned rider ID or None.
        created_tick, assigned_tick, accepted_tick, picked_up_tick,
        completed_tick: Simulated times of lifecycle events.
        distance: Manhattan distance between restaurant and customer.
    """

    def __init__(self, res_pos, cus_pos) -> None:
        """Create a pending order.

        Args:
            res_pos: Restaurant (x, y) as entered by the user.
            cus_pos: Customer (x, y) as entered by the user.

        Raises:
            ValueError: If either position does not contain two values.
        """
        res = tuple(res_pos)
        cus = tuple(cus_pos)
        if len(res) != 2 or len(cus) != 2:
            raise ValueError("Positions must contain exactly two coordinates")

        self.id = _next_order_id()
        self.raw_restaurant = (int(res[0]), int(res[1]))
        self.raw_customer = (int(cus[0]), int(cus[1]))
        self.res_pos = (snap_to_grid(res[0]), snap_to_grid(res[1]))
        self.cus_pos = (snap_to_grid(cus[0]), snap_to_grid(cus[1]))
        self.status = STATUS_PENDING
        self.rider_id: Optional[int] = None
        self.created_tick = _current_tick()
        self.assigned_tick: Optional[int] = None
        self.accepted_tick: Optional[int] = None
        self.picked_up_tick: Optional[int] = None
        self.completed_tick: Optional[int] = None
        self.distance = (abs(self.res_pos[0] - self.cus_pos[0])
                         + abs(self.res_pos[1] - self.cus_pos[1]))

    def __repr__(self) -> str:
        return (f"Order(id={self.id}, status={self.status}, "
                f"rider={self.rider_id})")

    @property
    def time_taken(self) -> Optional[int]:
        """Ticks from creation to completion, or None if not completed."""
        if self.completed_tick is None:
            return None
        return self.completed_tick - self.created_tick

    @property
    def efficiency(self) -> Optional[float]:
        """Delivery efficiency in units per tick, or None if unavailable."""
        taken = self.time_taken
        if not taken:
            return None
        return round(self.distance / taken, 2)

    def assign_to(self, rider_id: int) -> None:
        """Assign this order to a rider by appending it to ``rider.orders``.

        Args:
            rider_id: ID of the rider receiving the order.

        Raises:
            ValueError: If the order is not pending or the rider does not exist.
        """
        if self.status != STATUS_PENDING:
            raise ValueError(f"Order {self.id} is already {self.status}")
        rider = None
        for candidate in globalvar.get_value("riders", []):
            if candidate.rider_id == rider_id:
                rider = candidate
                break
        if rider is None:
            raise ValueError(f"Rider {rider_id} does not exist")
        self.rider_id = rider_id
        self.assigned_tick = _current_tick()
        self.status = STATUS_ASSIGNED
        rider.orders.append(self)
        logger.info("Order %s assigned to rider %s", self.id, rider_id)

    def mark_accepted(self, tick: int) -> None:
        """Record the tick at which the rider started the pickup."""
        if self.status == STATUS_PENDING:
            self.status = STATUS_ASSIGNED
        if self.assigned_tick is None:
            self.assigned_tick = tick
        self.accepted_tick = tick

    def mark_picked_up(self, tick: int) -> None:
        """Mark the order as picked up at the restaurant."""
        self.status = STATUS_PICKED_UP
        self.picked_up_tick = tick

    def mark_completed(self, tick: int) -> None:
        """Mark the order as delivered and record the completion time."""
        self.status = STATUS_COMPLETED
        self.completed_tick = tick
        logger.info("Order %s completed at tick %s", self.id, tick)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the order."""
        return {
            "id": self.id,
            "restaurant": list(self.res_pos),
            "customer": list(self.cus_pos),
            "raw_restaurant": list(self.raw_restaurant),
            "raw_customer": list(self.raw_customer),
            "status": self.status,
            "rider_id": self.rider_id,
            "created_tick": self.created_tick,
            "assigned_tick": self.assigned_tick,
            "accepted_tick": self.accepted_tick,
            "picked_up_tick": self.picked_up_tick,
            "completed_tick": self.completed_tick,
            "distance": self.distance,
            "time_taken": self.time_taken,
            "efficiency": self.efficiency,
        }
