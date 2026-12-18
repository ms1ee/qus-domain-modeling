"""Rider model: state machine, grid movement, and delivery log.

State transitions (performed inside :meth:`Rider.move`):

* Idle (0) -> Picking up (1) when an order is at the head of the queue.
* Picking up (1) -> Delivering (2) on arrival at the restaurant.
* Delivering (2) -> Idle (0) on delivery to the customer.

Every transition is appended to ``rider.log`` as a dictionary with the keys
"event" and "order_id" (plus tick, position and state for diagnostics).
Events: "spawn", "accepted_order", "arrived_at_merchant",
"delivered_to_customer".
"""

from __future__ import annotations

import logging
from typing import Any

import globalvar
from order_model import MAP_SIZE, STATUS_COMPLETED
from path_planner import PathPlanner, Point

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}
SPAWN_POINT: Point = (0, 0)   # street intersection at the origin of the map
DEFAULT_SPEED = 1             # units per tick (one coordinate unit per tick)


def _configured_speed() -> int:
    """Return the rider speed from the system configuration, or the default."""
    config = globalvar.get_value("config", {}) or {}
    try:
        speed = int(config.get("rider_speed", DEFAULT_SPEED))
    except (TypeError, ValueError):
        return DEFAULT_SPEED
    return speed if speed > 0 else DEFAULT_SPEED


def _current_tick() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("tick", 0) or 0)


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate (0-800).
        y: Current y coordinate (0-800).
        speed: Movement in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Queue of assigned orders; the first one is being served.
        special_case: True while the rider shares an x or y coordinate with
            its current target (straight-line movement).
        log: Chronological list of status-change records.
        route: Remaining waypoints of the current route.
        distance_travelled: Total units moved over the rider's lifetime.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider with status idle at the spawn point.

        Args:
            rider_id: Unique identifier assigned by the system manager.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = SPAWN_POINT
        self.speed = _configured_speed()
        self.state = STATE_IDLE
        self.orders: list[Any] = []
        self.special_case = False
        self.log: list[dict[str, Any]] = []
        self.route: list[Point] = []
        self.distance_travelled = 0
        self._leg_start_distance = 0
        self._planner = PathPlanner()
        self._log("spawn", None)

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles order acceptance, movement along the planned route, and the
        arrival/delivery state transitions with their log entries.
        """
        tick = _current_tick()
        if not self.orders:
            if self.state != STATE_IDLE or self.route:
                self.state = STATE_IDLE
                self.route = []
                self.special_case = False
            return

        order = self.orders[0]
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            self._leg_start_distance = self.distance_travelled
            order.mark_picking_up(tick)
            self._log("accepted_order", order.id)
            self._plan([order.restaurant_pos])

        if not self._step():
            return

        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.mark_delivering(tick)
            self._log("arrived_at_merchant", order.id)
            self._plan([order.customer_pos])
        elif self.state == STATE_DELIVERING:
            self.state = STATE_IDLE
            order.complete(tick, self.distance_travelled - self._leg_start_distance)
            self._log("delivered_to_customer", order.id)
            self.orders.pop(0)
            self.route = []
            self.special_case = False
            logger.info("Rider %d delivered order %d", self.rider_id, order.id)

    def recover(self) -> None:
        """Restore a consistent state after an unexpected error.

        Removes finished orders, clears the route, clamps coordinates to the
        map, and returns the rider to idle when nothing is queued.
        """
        logger.warning("Recovering rider %d", self.rider_id)
        self.orders = [o for o in self.orders if o.status != STATUS_COMPLETED]
        self.route = []
        self.x = min(max(int(self.x), 0), MAP_SIZE)
        self.y = min(max(int(self.y), 0), MAP_SIZE)
        self.special_case = False
        if not self.orders:
            self.state = STATE_IDLE

    def _plan(self, targets: list[Point]) -> None:
        """Compute the route from the current position through ``targets``.

        Args:
            targets: Ordered destinations for this leg.
        """
        self.route = self._planner.plan((self.x, self.y), targets, self._occupied_points())
        self.special_case = any(tx == self.x or ty == self.y for tx, ty in targets)

    def _step(self) -> bool:
        """Move up to ``speed`` units along the current route.

        Movement is axis-aligned: the rider first closes the x difference to
        the next waypoint, then the y difference.

        Returns:
            True when the route is exhausted (the rider has arrived).
        """
        budget = self.speed
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            if self.x != tx:
                step = min(budget, abs(tx - self.x))
                self.x += step if tx > self.x else -step
            elif self.y != ty:
                step = min(budget, abs(ty - self.y))
                self.y += step if ty > self.y else -step
            else:
                self.route.pop(0)
                continue
            budget -= step
            self.distance_travelled += step
            if (self.x, self.y) == (tx, ty):
                self.route.pop(0)
        return not self.route

    def _occupied_points(self) -> set[Point]:
        """Return the positions of all other riders."""
        riders = globalvar.get_value("riders", []) or []
        return {(r.x, r.y) for r in riders if r is not self}

    def _log(self, event: str, order_id: int | None) -> None:
        """Append a status-change record to the rider log.

        Args:
            event: Event name.
            order_id: Related order ID, or None.
        """
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": _current_tick(),
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
                "state_name": self.state_name,
            }
        )

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }
