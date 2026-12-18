"""Rider model: state machine, movement along streets and event logging."""

import logging
from typing import Any, Dict, List, Optional

from globalvar import get_value
from path_planner import PathPlanner, Point, clamp_coordinate

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_SPAWN_X = 50
DEFAULT_SPAWN_Y = 50
DEFAULT_SPEED = 100


def _now() -> int:
    """Return the current simulated tick from global storage."""
    return int(get_value("tick", 0) or 0)


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    State transitions:
        Idle (0) -> Picking Up (1) when an order is assigned (move()).
        Picking Up (1) -> Delivering (2) on arrival at the restaurant.
        Delivering (2) -> Idle (0) on delivery to the customer.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Movement budget in map units per tick.
        state: Current state enum (0, 1 or 2).
        orders: Assigned orders; the first entry is the active order.
        special_case: True while the rider is directly above or below its
            current target (straight-street movement).
        log: Chronological event entries. Each entry is a dict with keys
            "event", "order_id", "tick", "x", "y" and "state".
    """

    def __init__(
        self,
        rider_id: int,
        x: int = DEFAULT_SPAWN_X,
        y: int = DEFAULT_SPAWN_Y,
        speed: int = DEFAULT_SPEED,
    ) -> None:
        """Create a rider in the idle state and log its spawn.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (default cell center 50).
            y: Initial y coordinate (default cell center 50).
            speed: Movement speed in units per tick (must be positive).

        Raises:
            ValueError: If speed is not positive.
        """
        if isinstance(speed, bool) or not isinstance(speed, int) or speed <= 0:
            raise ValueError(f"speed must be a positive integer, got {speed!r}")
        self.rider_id: int = int(rider_id)
        self.x: int = clamp_coordinate(x)
        self.y: int = clamp_coordinate(y)
        self.speed: int = speed
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._route: List[Point] = []
        self._target: Optional[Point] = None
        self._record("spawn", None)

    # ------------------------------------------------------------------ helpers
    @property
    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return self.x, self.y

    def current_order(self) -> Optional[Any]:
        """Return the active order (first in the list) or None."""
        return self.orders[0] if self.orders else None

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
        }

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order %s) at (%d,%d)", self.rider_id, event, order_id, self.x, self.y)

    def _reset_to_idle(self) -> None:
        """Return the rider to the idle state and clear route data."""
        self.state = STATE_IDLE
        self._route = []
        self._target = None
        self.special_case = False

    def _set_target(self, goal: Point) -> None:
        """Set a new movement target and plan the street route to it.

        Other riders' positions are passed to the planner so that corner
        points already occupied are avoided where possible.
        """
        self._target = goal
        avoid = {
            (rider.x, rider.y)
            for rider in (get_value("riders", []) or [])
            if rider is not self
        }
        self._route = self._planner.plan(self.position, goal, avoid)
        self.special_case = self.x == goal[0] and self.y != goal[1]

    def _advance(self) -> None:
        """Spend this tick's movement budget along the planned route.

        Movement is performed horizontally first within each waypoint
        segment, then vertically. Reached waypoints are removed.
        """
        budget = self.speed
        while budget > 0 and self._route:
            wx, wy = self._route[0]
            dx = wx - self.x
            if dx != 0:
                step = min(abs(dx), budget)
                self.x += step if dx > 0 else -step
                budget -= step
            dy = wy - self.y
            if dy != 0 and budget > 0:
                step = min(abs(dy), budget)
                self.y += step if dy > 0 else -step
                budget -= step
            if self.x == wx and self.y == wy:
                self._route.pop(0)

    def _process_arrivals(self) -> None:
        """Handle arrivals at the pickup and delivery locations.

        Loops so that a zero-length leg (already at the target) is completed
        within the same tick.
        """
        while self.orders and self.state != STATE_IDLE and not self._route:
            order = self.orders[0]
            if self.state == STATE_PICKING_UP:
                self._record("arrived_at_merchant", order.id)
                self.state = STATE_DELIVERING
                self._set_target(order.customer_pos)
            else:
                self._record("delivered_to_customer", order.id)
                order.complete(_now())
                self.orders.pop(0)
                self._reset_to_idle()

    # --------------------------------------------------------------- public API
    def move(self) -> None:
        """Advance the rider by one tick.

        Performs the Idle -> Picking Up transition when an order has been
        appended to ``orders``, moves along the planned route, and handles
        arrival-based transitions and their log entries.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning("Rider %d had state %d without orders; resetting", self.rider_id, self.state)
                self._reset_to_idle()
            return
        if self.state == STATE_IDLE:
            order = self.orders[0]
            self.state = STATE_PICKING_UP
            order.status = "in_progress"
            self._record("accepted_order", order.id)
            self._set_target(order.restaurant_pos)
        self._advance()
        self._process_arrivals()
