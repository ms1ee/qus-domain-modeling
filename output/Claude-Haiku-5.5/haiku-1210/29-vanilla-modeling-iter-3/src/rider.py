"""Rider entity: state machine, grid movement and event logging.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (driving to the restaurant)
    2 - delivering (driving to the customer)

Each call to :meth:`Rider.move` advances the rider by one tick.
"""

from __future__ import annotations

import logging
import math
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner, Route

logger = logging.getLogger(__name__)

SPAWN_X = 435
SPAWN_Y = 385
DEFAULT_SPEED = 10

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {STATE_IDLE: "idle", STATE_PICKING_UP: "picking up",
               STATE_DELIVERING: "delivering"}

_planner = PathPlanner()


class Rider:
    """A delivery rider that moves on the grid and serves orders."""

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the default spawn location, idle.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id: int = rider_id
        self.x: int = SPAWN_X
        self.y: int = SPAWN_Y
        self.speed: int = DEFAULT_SPEED
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._route: Optional[Route] = None
        self._route_goal: Optional[Tuple[int, int]] = None
        self._segment: int = 0
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _now() -> int:
        """Return the current simulated tick."""
        value = globalvar.get_value("time")
        return int(value) if value is not None else 0

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "time": self._now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s (order=%s) at (%s,%s)",
                     self.rider_id, event, order_id, self.x, self.y)

    def position(self) -> Tuple[int, int]:
        """Return the current ``(x, y)`` position."""
        return self.x, self.y

    def distance_to(self, point: Tuple[int, int]) -> float:
        """Return the Euclidean distance from the rider to ``point``."""
        return math.hypot(self.x - point[0], self.y - point[1])

    def is_idle(self) -> bool:
        """Return ``True`` when the rider can accept a new order."""
        return self.state == STATE_IDLE and not self.orders

    def state_name(self) -> str:
        """Return a human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def reset_to_idle(self) -> None:
        """Force the rider back to idle (used for error recovery)."""
        self.state = STATE_IDLE
        self._clear_route()
        self.special_case = False

    def _clear_route(self) -> None:
        """Forget the currently planned route."""
        self._route = None
        self._route_goal = None
        self._segment = 0

    def _plan_route(self, target: Tuple[int, int]) -> None:
        """Plan a new route from the current position to ``target``."""
        start = self.position()
        self._route = _planner.plan(start, target)
        self._route_goal = target
        self._segment = 0
        self.special_case = start != target and PathPlanner.is_aligned(start, target)

    def _advance(self, steps: int) -> None:
        """Move along the planned route by up to ``steps`` units."""
        if self._route is None:
            return
        points = self._route.waypoints
        x, y = self.x, self.y
        while steps > 0 and self._segment < len(points) - 1:
            nxt = points[self._segment + 1]
            dist = abs(nxt.x - x) + abs(nxt.y - y)
            if dist <= steps:
                x, y = nxt.x, nxt.y
                steps -= dist
                self._segment += 1
            else:
                if nxt.x != x:
                    x += (1 if nxt.x > x else -1) * steps
                else:
                    y += (1 if nxt.y > y else -1) * steps
                steps = 0
        self.x, self.y = x, y

    def _arrive(self, order: Any) -> None:
        """Handle reaching the current target and transition state."""
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            self._clear_route()
            order.set_status("delivering")
            self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            order.complete(self._now())
            self.orders.remove(order)
            self.state = STATE_IDLE
            self._clear_route()
            self.special_case = False
            self._record("delivered_to_customer", order.id)

    # ------------------------------------------------------------------
    # Public behaviour
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the idle → picking up transition when an order has been
        assigned, moves towards the current target, and performs the
        picking up → delivering and delivering → idle transitions on arrival.
        """
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self.state = STATE_PICKING_UP
            self._clear_route()
            self.orders[0].set_status("picking_up")
            self._record("accepted_order", self.orders[0].id)

        if not self.orders:
            logger.warning("Rider %s was busy without orders; resetting", self.rider_id)
            self.reset_to_idle()
            return

        order = self.orders[0]
        target = order.res_pos if self.state == STATE_PICKING_UP else order.cus_pos
        if self.position() != tuple(target):
            if self._route is None or self._route_goal != tuple(target):
                self._plan_route(tuple(target))
            self._advance(self.speed)
        if self.position() == tuple(target):
            self._arrive(order)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
            "log": list(self.log),
        }
