"""Rider model: state machine, grid movement and event logging.

State transitions:
    IDLE (0) -> PICKING_UP (1) when an order is appended to ``orders``
    PICKING_UP (1) -> DELIVERING (2) on reaching the restaurant
    DELIVERING (2) -> IDLE (0) (or PICKING_UP for the next order) on delivery
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from grid_map import GridMap
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Riders start at the center point of the center grid cell of the 8x8 map.
START_X = 450
START_Y = 450
DEFAULT_SPEED = 10

Point = Tuple[int, int]


def _now() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("current_tick", 0) or 0)


class Rider:
    """A delivery rider that moves on the grid and serves orders."""

    def __init__(self, rider_id: int) -> None:
        """Create a rider in the idle state at the center grid cell point.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id: int = int(rider_id)
        self.x: int = START_X
        self.y: int = START_Y
        self.speed: int = int(globalvar.get_value("rider_speed", DEFAULT_SPEED) or DEFAULT_SPEED)
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.route: List[Point] = []
        self.target: Optional[Point] = None
        self.distance_travelled: float = 0.0
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner(GridMap())
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position of the rider."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self) -> None:
        """Advance the rider by one tick.

        Performs state transitions, movement along the planned route and
        records the corresponding log entries.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning("Rider %d had state %d without orders; resetting",
                               self.rider_id, self.state)
            self._become_idle()
            return

        if self.state == STATE_IDLE:
            self._start_pickup()

        if self.state == STATE_PICKING_UP:
            self._advance()
            if self._at_target():
                self._on_arrive_merchant()
        elif self.state == STATE_DELIVERING:
            self._advance()
            if self._at_target():
                self._on_deliver()

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "time": _now(),
            "rider_id": self.rider_id,
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d %s order=%s at (%d,%d)",
                     self.rider_id, event, order_id, self.x, self.y)

    def _set_route(self, target: Point) -> None:
        """Plan a route to ``target`` and update the special case flag."""
        start = (self.x, self.y)
        self.target = target
        self.route = self._planner.plan(start, target)
        self.special_case = PathPlanner.is_aligned(start, target)

    def _become_idle(self) -> None:
        """Reset the rider to the idle state."""
        self.state = STATE_IDLE
        self.route = []
        self.target = None
        self.special_case = False

    def _start_pickup(self) -> None:
        """Begin the pickup trip for the first order in the queue."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._record("accepted_order", order.id)
        self._set_route(order.restaurant)

    def _on_arrive_merchant(self) -> None:
        """Handle arrival at the restaurant and head to the customer."""
        order = self.orders[0]
        self.state = STATE_DELIVERING
        order.status = "delivering"
        self._record("arrived_at_merchant", order.id)
        self._set_route(order.customer)

    def _on_deliver(self) -> None:
        """Handle delivery to the customer and release the order."""
        order = self.orders.pop(0)
        order.complete(_now())
        self._record("delivered_to_customer", order.id)
        revenue = int(globalvar.get_value("delivery_revenue", 0) or 0)
        globalvar.set_value("funds", int(globalvar.get_value("funds", 0) or 0) + revenue)
        if self.orders:
            self._start_pickup()
        else:
            self._become_idle()

    def _at_target(self) -> bool:
        """Return True if the rider stands on its current target."""
        return self.target is not None and (self.x, self.y) == self.target

    def _advance(self) -> None:
        """Move along the planned route by up to ``speed`` units."""
        budget = self.speed
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            if (self.x, self.y) == (tx, ty):
                self.route.pop(0)
                continue
            dx = tx - self.x
            dy = ty - self.y
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            self.distance_travelled += step
            if (self.x, self.y) == (tx, ty):
                self.route.pop(0)
