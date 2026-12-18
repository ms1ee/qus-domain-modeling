"""Rider model: state machine, order queue and movement.

State machine:
    IDLE (0)        -> PICKING_UP (1) when an order is accepted
    PICKING_UP (1)  -> DELIVERING (2) on arrival at the restaurant
    DELIVERING (2)  -> IDLE (0) (or PICKING_UP for the next queued order)
                       on delivery to the customer

Orders are assigned by appending them to ``rider.orders``; the rider picks
up new entries on the next ``move()`` call (or immediately via
``accept_order``) and logs an ``accepted_order`` event.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import globalvar
from path_planner import PathPlanner, Point

logger = logging.getLogger("dispatch.rider")

INITIAL_X = 435
INITIAL_Y = 385
DEFAULT_SPEED = 10

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

MAX_ARRIVAL_CHAIN = 3  # guards against zero-length route loops


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current integer coordinates.
        speed: Distance units travelled per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: FIFO list of assigned orders; ``orders[0]`` is active.
        special_case: True while moving straight to a target directly
            above/below/beside the rider.
        route: Remaining waypoints for the current leg.
        log: Chronological list of event dictionaries.
    """

    def __init__(
        self,
        rider_id: int,
        x: int = INITIAL_X,
        y: int = INITIAL_Y,
        speed: int = DEFAULT_SPEED,
    ) -> None:
        """Create a rider and log its spawn event.

        Args:
            rider_id: Unique integer identifier.
            x: Initial x coordinate (default 435).
            y: Initial y coordinate (default 385).
            speed: Units per tick (default 10).

        Raises:
            TypeError: If rider_id is not an integer.
            ValueError: If speed is not positive.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise TypeError("rider_id must be an integer")
        if speed <= 0:
            raise ValueError("speed must be positive")
        self.rider_id: int = rider_id
        self.x: int = int(x)
        self.y: int = int(y)
        self.speed: int = int(speed)
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.route: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self._accepted_ids: set = set()
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Properties and helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return the human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def is_idle(self) -> bool:
        """Return True if the rider has no state activity and no orders."""
        return self.state == STATE_IDLE and not self.orders

    def planned_route(self) -> List[Point]:
        """Return a copy of the remaining waypoints for the current leg."""
        return list(self.route)

    def _now(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a log entry describing a key moment for this rider."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s event=%s order=%s", self.rider_id, event, order_id)

    def _others_positions(self) -> List[Point]:
        """Return positions of all other riders (for conflict avoidance)."""
        riders = globalvar.get_value("riders", []) or []
        return [r.position for r in riders if r is not self]

    def _plan_route(self, goal: Point) -> None:
        """Compute the route to ``goal`` and update the special-case flag."""
        self.route = PathPlanner.plan(self.position, goal, self._others_positions())
        self.special_case = (
            PathPlanner.is_straight(self.position, goal) and self.position != tuple(goal)
        )

    # ------------------------------------------------------------------
    # Order handling
    # ------------------------------------------------------------------
    def accept_order(self, order: Any) -> None:
        """Assign an order to this rider immediately.

        Appends the order to ``orders`` and processes the acceptance.

        Args:
            order: An ``Order`` instance.

        Raises:
            ValueError: If the order is already assigned to this rider.
        """
        if any(existing is order for existing in self.orders):
            raise ValueError(f"Order {order.id} already assigned to rider {self.rider_id}")
        self.orders.append(order)
        self._sync_new_orders()

    def _sync_new_orders(self) -> None:
        """Log acceptance of new orders and start pickup if idle."""
        for order in self.orders:
            if order.id not in self._accepted_ids:
                self._accepted_ids.add(order.id)
                self._record("accepted_order", order.id)
        if self.state == STATE_IDLE and self.orders:
            self.state = STATE_PICKING_UP
            self._plan_route(self.orders[0].res_pos)

    def _process_arrivals(self) -> None:
        """Handle arrival at the current target, performing state transitions."""
        guard = 0
        while self.state != STATE_IDLE and not self.route and guard < MAX_ARRIVAL_CHAIN:
            guard += 1
            if not self.orders:
                self.state = STATE_IDLE
                break
            if self.state == STATE_PICKING_UP:
                order = self.orders[0]
                self._record("arrived_at_merchant", order.id)
                self.state = STATE_DELIVERING
                self._plan_route(order.cus_pos)
            elif self.state == STATE_DELIVERING:
                order = self.orders.pop(0)
                order.complete(self._now(), self.rider_id)
                self._record("delivered_to_customer", order.id)
                self._accepted_ids.discard(order.id)
                if self.orders:
                    self.state = STATE_PICKING_UP
                    self._plan_route(self.orders[0].res_pos)
                else:
                    self.state = STATE_IDLE
                    self.route = []
                    self.special_case = False

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _advance(self) -> None:
        """Move up to ``speed`` units along the planned route."""
        remaining = self.speed
        while remaining > 0 and self.route:
            wx, wy = self.route[0]
            dx = wx - self.x
            dy = wy - self.y
            if dx == 0 and dy == 0:
                self.route.pop(0)
                continue
            move_x = min(remaining, abs(dx))
            if dx:
                self.x += move_x if dx > 0 else -move_x
            remaining -= move_x
            move_y = min(remaining, abs(dy))
            if dy:
                self.y += move_y if dy > 0 else -move_y
            remaining -= move_y
            if (self.x, self.y) == (wx, wy):
                self.route.pop(0)

    def move(self) -> None:
        """Advance the rider by one tick.

        Order of operations:
            1. Register newly assigned orders (``accepted_order`` event).
            2. Handle arrivals at targets (state transitions).
            3. Move along the route if the rider is busy.
            4. Handle arrivals reached during this tick.
        """
        self._sync_new_orders()
        self._process_arrivals()
        if self.state == STATE_IDLE:
            return
        self._advance()
        self._process_arrivals()

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of this rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
        }

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
            f"state={self.state_name}, orders={len(self.orders)})"
        )
