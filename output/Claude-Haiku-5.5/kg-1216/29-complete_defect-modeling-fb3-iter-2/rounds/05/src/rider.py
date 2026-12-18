"""Rider model: state machine, street-based movement and event log."""

import logging
from typing import Any, Dict, List, Optional, Tuple

from globalvar import get_value
from path_planner import MAX_WAIT_TICKS, PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Riders spawn at the map centre, an intersection of grid lines (streets are
# the grid lines at multiples of 100, see PRD section 2.4).
SPAWN_X = 400
SPAWN_Y = 400
DEFAULT_SPEED = 10


class Rider:
    """A delivery rider.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (integers, starts at the map centre).
        speed: Movement in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True while aligned with the target on the same street.
        wait_ticks: Consecutive ticks spent waiting for a blocked cell.
        log: Event entries with keys event, order_id, tick, x, y, state.
    """

    def __init__(self, rider_id: int) -> None:
        config = get_value("config") or {}
        self.rider_id = int(rider_id)
        self.x = SPAWN_X
        self.y = SPAWN_Y
        self.speed = int(config.get("rider_speed", DEFAULT_SPEED))
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.wait_ticks = 0
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    @property
    def position(self) -> Tuple[int, int]:
        """Return the current (x, y) position as a tuple."""
        return (self.x, self.y)

    def _current_tick(self) -> int:
        """Return the current simulated tick."""
        return int(get_value("current_tick") or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self._current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s event %s order %s", self.rider_id, event, order_id)

    def move(self) -> None:
        """Advance the rider by one tick.

        State transitions:
            Idle -> Picking Up when an order is present (event accepted_order).
            Picking Up -> Delivering on reaching the restaurant
                (event arrived_at_merchant).
            Delivering -> Idle on reaching the customer
                (event delivered_to_customer).
        """
        if not self.orders:
            self.state = STATE_IDLE
            self.special_case = False
            return

        order = self.orders[0]

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            order.status = "picking_up"
            self._record("accepted_order", order.id)

        if self.state == STATE_PICKING_UP:
            if self._advance_towards(order.restaurant_x, order.restaurant_y):
                self.state = STATE_DELIVERING
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id)
            return

        if self.state == STATE_DELIVERING:
            if self._advance_towards(order.customer_x, order.customer_y):
                self._finish_order(order)

    def _advance_towards(self, tx: int, ty: int) -> bool:
        """Take one movement step toward a target.

        Returns:
            True if the rider is at the target after this tick.
        """
        if (self.x, self.y) == (tx, ty):
            self.special_case = False
            self.wait_ticks = 0
            return True

        nx, ny = PathPlanner.next_position(self.x, self.y, tx, ty, self.speed)
        riders = get_value("riders") or []
        if (PathPlanner.is_occupied(nx, ny, self.rider_id, riders)
                and self.wait_ticks < MAX_WAIT_TICKS):
            # Conflict avoidance: yield for a few ticks, then proceed to
            # prevent permanent deadlock.
            self.wait_ticks += 1
            return False

        self.wait_ticks = 0
        self.x, self.y = nx, ny
        self.special_case = PathPlanner.is_directly_aligned(self.x, self.y, tx, ty)
        return (self.x, self.y) == (tx, ty)

    def _finish_order(self, order: Any) -> None:
        """Complete the active order and release the rider."""
        order.complete(self._current_tick())
        self.orders.pop(0)
        self.state = STATE_IDLE
        self.special_case = False
        self._record("delivered_to_customer", order.id)
        system = get_value("system")
        if system is not None:
            system.on_delivery(order)

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={STATE_NAMES.get(self.state, self.state)}, "
                f"orders={len(self.orders)})")
