"""Rider model: movement, state machine and event logging.

State machine:
    0 idle -> 1 picking up (an order was appended to ``orders``)
    1 picking up -> 2 delivering (arrived at restaurant)
    2 delivering -> 0 idle (order delivered and removed from ``orders``)
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_LABELS = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


def _current_tick() -> int:
    """Return the current simulation tick from the global store."""
    return int(globalvar.get_value("current_tick", 0))


def _step(delta: int, limit: int) -> int:
    """Return a signed movement of at most ``limit`` units towards ``delta``.

    Args:
        delta: Signed remaining distance on one axis.
        limit: Maximum absolute movement allowed.

    Returns:
        Signed movement value.
    """
    if delta == 0 or limit <= 0:
        return 0
    magnitude = min(abs(delta), limit)
    return magnitude if delta > 0 else -magnitude


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True while following a straight-line special route.
        log: List of event dictionaries (keys include "event" and "order_id").
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the configured spawn point in idle state.

        Args:
            rider_id: Unique identifier for the rider.
        """
        config = globalvar.get_value("config", {}) or {}
        self.rider_id = int(rider_id)
        self.x = int(config.get("spawn_x", 435))
        self.y = int(config.get("spawn_y", 385))
        self.speed = int(config.get("rider_speed", 10))
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner(speed=self.speed)
        self._path: List[Tuple[int, int]] = []
        self._record("spawn", None)

    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def state_label(self) -> str:
        """Human-readable state name."""
        return STATE_LABELS.get(self.state, "unknown")

    @property
    def has_path(self) -> bool:
        """True when the rider still has waypoints to visit."""
        return bool(self._path)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s order=%s", self.rider_id, event, order_id)

    def _plan_to(self, target: Tuple[int, int]) -> None:
        """Compute the route from the current position to ``target``.

        Args:
            target: Destination point.
        """
        path = self._planner.plan((self.x, self.y), target)
        self._path = list(path.waypoints)
        self.special_case = path.straight

    def _advance(self) -> None:
        """Move along the planned path by up to ``speed`` units (Manhattan)."""
        budget = self.speed
        while budget > 0 and self._path:
            tx, ty = self._path[0]
            dx = tx - self.x
            dy = ty - self.y
            distance = abs(dx) + abs(dy)
            if distance == 0:
                self._path.pop(0)
                continue
            if distance <= budget:
                self.x, self.y = tx, ty
                budget -= distance
                self._path.pop(0)
                continue
            step_x = _step(dx, budget)
            self.x += step_x
            left = budget - abs(step_x)
            if left > 0:
                self.y += _step(dy, left)
            budget = 0

    def _arrive_at_merchant(self, tick: int) -> None:
        """Handle arrival at the restaurant: switch to delivering.

        Args:
            tick: Current simulation tick.
        """
        order = self.orders[0]
        self.state = STATE_DELIVERING
        order.status = "delivering"
        self._record("arrived_at_merchant", order.id)
        self._plan_to(order.customer_pos)

    def _complete_order(self, tick: int) -> None:
        """Handle delivery: remove the order and release the rider.

        Args:
            tick: Current simulation tick.
        """
        order = self.orders.pop(0)
        order.complete(tick)
        self._record("delivered_to_customer", order.id)
        self.state = STATE_IDLE
        self._path = []
        self.special_case = False

    def move(self) -> None:
        """Advance the rider by one tick.

        Performs state transitions and records log entries for accepted
        orders, arrival at the restaurant and delivery to the customer.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning("Rider %d had no orders; resetting to idle",
                               self.rider_id)
                self.state = STATE_IDLE
                self._path = []
            return

        if self.state == STATE_IDLE:
            order = self.orders[0]
            self.state = STATE_PICKING_UP
            order.status = "picking_up"
            self._record("accepted_order", order.id)
            self._plan_to(order.restaurant_pos)

        if self.state == STATE_PICKING_UP:
            self._advance()
            if not self._path:
                self._arrive_at_merchant(_current_tick())
            return

        if self.state == STATE_DELIVERING:
            self._advance()
            if not self._path:
                self._complete_order(_current_tick())
