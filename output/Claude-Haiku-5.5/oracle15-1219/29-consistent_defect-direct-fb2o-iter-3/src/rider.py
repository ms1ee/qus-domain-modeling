"""Rider model: movement, state machine and order execution."""

import logging
from typing import Any, Dict, List, Optional, Tuple

from globalvar import get_value
from order_model import (
    STATUS_ASSIGNED,
    STATUS_COMPLETED,
    STATUS_DELIVERING,
    STATUS_PICKING_UP,
    Order,
)
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

RIDER_SPEED = 10
START_X = 400
START_Y = 400

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


class Rider:
    """A delivery rider that moves along streets and executes orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        location: Current ``(x, y)`` tuple (read/write alias of x and y).
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Orders currently assigned to the rider and not yet delivered.
            Completed orders are removed here and kept in the global order
            history.
        special_case: True while the rider is directly above or below its target.
        total_distance: Total units travelled.
        log: Status change records. Each entry is a dict with keys
            ``event``, ``order_id``, ``tick``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id: int, x: int = START_X, y: int = START_Y,
                 speed: int = RIDER_SPEED):
        """Create a rider idle at the given position.

        Args:
            rider_id: Unique identifier.
            x: Initial X coordinate.
            y: Initial Y coordinate.
            speed: Movement speed in units per tick.
        """
        self.rider_id = rider_id
        self.x = x
        self.y = y
        self.speed = speed
        self.state = IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.total_distance = 0
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._log_event(EVENT_SPAWN, None)

    @property
    def location(self) -> Tuple[int, int]:
        """Current ``(x, y)`` location."""
        return (self.x, self.y)

    @location.setter
    def location(self, value: Tuple[int, int]) -> None:
        """Set the current location from an ``(x, y)`` pair."""
        self.x, self.y = int(value[0]), int(value[1])

    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position (same as :attr:`location`)."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self) -> List[Order]:
        """Return assigned orders that have not been completed, in queue order."""
        return [order for order in self.orders if order.status != STATUS_COMPLETED]

    def current_order(self) -> Optional[Order]:
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def is_idle(self) -> bool:
        """Return True when the rider is idle and holds no active order."""
        return self.state == IDLE and not self.active_orders()

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles order acceptance, movement along streets, arrival at the
        restaurant, delivery, and the resulting state transitions. Each
        transition writes an entry to ``log``.

        Returns:
            None
        """
        order = self.current_order()
        if order is None:
            if self.state != IDLE:
                logger.warning("Rider %s had no active order; resetting to idle", self.rider_id)
                self.state = IDLE
            self.special_case = False
            return

        if self.state == IDLE or order.status == STATUS_ASSIGNED:
            self._accept_order(order)

        if self.state == PICKING_UP:
            self._travel_to(order.res_pos)
            if self.position == order.res_pos:
                self._arrive_at_merchant(order)
        elif self.state == DELIVERING:
            self._travel_to(order.cus_pos)
            if self.position == order.cus_pos:
                self._deliver(order)

    def _accept_order(self, order: Order) -> None:
        """Idle -> picking up when an order is accepted."""
        self.state = PICKING_UP
        order.status = STATUS_PICKING_UP
        self._log_event(EVENT_ACCEPTED, order.id)
        logger.info("Rider %s accepted order %s", self.rider_id, order.id)

    def _arrive_at_merchant(self, order: Order) -> None:
        """Picking up -> delivering on arrival at the restaurant."""
        self.state = DELIVERING
        order.status = STATUS_DELIVERING
        order.pickup_time = get_value("tick", 0)
        self._log_event(EVENT_ARRIVED_MERCHANT, order.id)

    def _deliver(self, order: Order) -> None:
        """Complete the order, release the rider to idle and drop it from the active list.

        The order remains in the global order history with status completed.
        Any further queued order is accepted on the next tick.
        """
        order.mark_completed(get_value("tick", 0))
        self._log_event(EVENT_DELIVERED, order.id)
        if order in self.orders:
            self.orders.remove(order)
        self.state = IDLE
        self.special_case = False

    def _travel_to(self, target: Tuple[int, int]) -> None:
        """Move towards a target along streets for one tick."""
        tx, ty = target
        nx, ny = self._planner.next_position(self.x, self.y, tx, ty, self.speed)
        self.total_distance += abs(nx - self.x) + abs(ny - self.y)
        self.x, self.y = nx, ny
        self.special_case = self.x == tx and self.y != ty

    def _log_event(self, event: str, order_id: Optional[int]) -> None:
        """Append a status change record to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": get_value("tick", 0),
            "x": self.x,
            "y": self.y,
            "state": self.state_name,
        })

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={self.state_name}, active={len(self.active_orders())})")
