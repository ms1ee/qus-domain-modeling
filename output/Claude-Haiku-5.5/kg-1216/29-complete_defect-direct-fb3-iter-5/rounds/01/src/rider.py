"""Rider entity: state machine, street-grid movement, and event logging.

State machine:
    IDLE (0)        -> PICKING_UP (1)  when an order is assigned
    PICKING_UP (1)  -> DELIVERING (2)  on arrival at the restaurant
    DELIVERING (2)  -> IDLE (0)        on delivery (or PICKING_UP for the next order)

Movement is non-blocking: riders may share a point, so the simulation cannot
deadlock. The path planner additionally steers around corners occupied by
other riders when an alternative exists.
"""

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

import globalvar
from order_model import Order
from path_planner import PathPlanner

LOGGER = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

MAX_LOG_ENTRIES = 5000
Point = Tuple[int, int]


class Rider:
    """A delivery rider that travels along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; index 0 is the order currently being served.
        special_case: True while the rider is directly above/below or level
            with its current target.
        route: Remaining waypoints for the current leg.
        log: Chronological event dictionaries with keys including "event" and
            "order_id".
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the depot and log its spawn.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id = int(rider_id)
        self.x = int(globalvar.get_setting("start_x"))
        self.y = int(globalvar.get_setting("start_y"))
        self.speed = int(globalvar.get_setting("rider_speed"))
        self.state = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.route: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self._accepted_ids: Set[int] = set()
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------
    def position(self) -> Point:
        """Return the current (x, y) position."""
        return (self.x, self.y)

    def move(self) -> List[Order]:
        """Advance the rider by one tick.

        Handles order acceptance, state transitions, arrival events, and
        movement up to ``speed`` units along the planned route.

        Returns:
            Orders completed (delivered to the customer) during this tick.
        """
        self._accept_new_orders()
        completed: List[Order] = []
        if self.state == STATE_IDLE:
            return completed

        remaining = self.speed
        while True:
            if not self.route:
                if self.state == STATE_IDLE:
                    break
                finished = self._on_leg_end()
                if finished is not None:
                    completed.append(finished)
                continue
            target = self.route[0]
            if self.position() == target:
                self.route.pop(0)
                continue
            if remaining <= 0:
                break
            remaining -= self._advance(target, remaining)
        return completed

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the rider to a JSON-compatible dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES[self.state],
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "log": list(self.log),
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID, or None.
        """
        self.log.append(
            {
                "time": int(globalvar.get_value("tick", 0)),
                "event": event,
                "order_id": order_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
                "state_name": STATE_NAMES[self.state],
            }
        )
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]
        LOGGER.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)

    def _other_positions(self) -> List[Point]:
        """Return the positions of all other riders (for conflict avoidance)."""
        riders = globalvar.get_value("riders", []) or []
        return [r.position() for r in riders if r is not self]

    def _plan_to(self, goal: Point) -> None:
        """Plan the route from the current position to a goal.

        Args:
            goal: Target point (cell centre).
        """
        self.route = PathPlanner.plan(self.position(), goal, self._other_positions())
        self.special_case = bool(self.route) and (
            self.x == goal[0] or self.y == goal[1]
        )

    def _accept_new_orders(self) -> None:
        """Log newly assigned orders and start pickup if the rider is idle."""
        for order in self.orders:
            if order.id not in self._accepted_ids:
                self._accepted_ids.add(order.id)
                self._record("accepted_order", order.id)
        if self.state == STATE_IDLE and self.orders:
            self._start_pickup()

    def _start_pickup(self) -> None:
        """Begin the pickup leg toward the head order's restaurant."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._plan_to(order.res_pos)

    def _on_leg_end(self) -> Optional[Order]:
        """Handle reaching the end of the current route.

        Returns:
            The order if it was delivered on this call, otherwise None.
        """
        if not self.orders:
            self.state = STATE_IDLE
            self.route = []
            self.special_case = False
            return None

        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self._record("arrived_at_merchant", order.id)
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self._plan_to(order.cus_pos)
            return None

        if self.state == STATE_DELIVERING:
            self._record("delivered_to_customer", order.id)
            self.orders.pop(0)
            self._accepted_ids.discard(order.id)
            order.complete(int(globalvar.get_value("tick", 0)))
            if self.orders:
                self._start_pickup()
            else:
                self.state = STATE_IDLE
                self.route = []
                self.special_case = False
            return order
        return None

    def _advance(self, target: Point, budget: int) -> int:
        """Move toward an axis-aligned target by at most ``budget`` units.

        Args:
            target: Waypoint to approach.
            budget: Maximum distance to travel this step.

        Returns:
            The distance actually travelled.
        """
        tx, ty = target
        moved = 0
        if self.x != tx and budget > 0:
            step = min(budget, abs(tx - self.x))
            self.x += step if tx > self.x else -step
            moved += step
            budget -= step
        if self.y != ty and budget > 0:
            step = min(budget, abs(ty - self.y))
            self.y += step if ty > self.y else -step
            moved += step
        return moved
