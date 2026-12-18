"""Rider model: state machine, route following and event logging.

State transitions:
    IDLE (0)        -> PICKING_UP (1)  when an order is accepted
    PICKING_UP (1)  -> DELIVERING (2)  on arrival at the restaurant
    DELIVERING (2)  -> IDLE (0)        on delivery to the customer

Log events recorded in ``Rider.log``:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer"
"""

import logging
from typing import Any, Dict, List

from globalvar import get_value
from location import Location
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

# Initial attributes of every newly created rider.
# The spawn point is the map centre, which lies on a street intersection.
DEFAULT_SPAWN_X = 400
DEFAULT_SPAWN_Y = 400
DEFAULT_SPEED = 10


class Rider:
    """A delivery rider moving on the street grid.

    The current position is held in ``location`` (a Location object).
    ``x``, ``y`` and ``position`` give convenient access to it.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the default spawn point in the idle state.

        Args:
            rider_id: Unique identifier issued by the system.
        """
        self.rider_id = int(rider_id)
        self.location = Location(DEFAULT_SPAWN_X, DEFAULT_SPAWN_Y)
        self.speed = DEFAULT_SPEED
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.route_points: List[tuple] = []
        self.distance_travelled = 0
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Position accessors
    # ------------------------------------------------------------------
    @property
    def x(self) -> int:
        """Current x coordinate."""
        return self.location.x

    @x.setter
    def x(self, value: int) -> None:
        self.location.x = int(value)

    @property
    def y(self) -> int:
        """Current y coordinate."""
        return self.location.y

    @y.setter
    def y(self, value: int) -> None:
        self.location.y = int(value)

    @property
    def position(self) -> Location:
        """Current position as a Location object."""
        return self.location

    @property
    def coords(self) -> tuple:
        """Current position as a plain ``(x, y)`` tuple."""
        return (self.location.x, self.location.y)

    @property
    def state_name(self) -> str:
        """Return a human readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _tick(self) -> int:
        """Return the current simulated tick."""
        return int(get_value("current_tick", 0) or 0)

    def _record(self, event: str, order_id) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "tick": self._tick(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %s: %s (order %s)", self.rider_id, event, order_id)

    def _set_route(self, goal: tuple) -> None:
        """Plan a route from the current position to ``goal``."""
        route = self._planner.plan(self.coords, goal, self.speed)
        self.route_points = list(route.waypoints)
        self.special_case = route.special_case

    def _follow_route(self, remaining: int) -> int:
        """Advance along the planned route using at most ``remaining`` units.

        Returns:
            The unused movement budget.
        """
        while remaining > 0 and self.route_points:
            tx, ty = self.route_points[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist <= remaining:
                self.x, self.y = tx, ty
                self.route_points.pop(0)
                self.distance_travelled += dist
                remaining -= dist
            else:
                step = remaining
                move_x = min(abs(dx), step) * (1 if dx > 0 else -1 if dx < 0 else 0)
                self.x += move_x
                step -= abs(move_x)
                move_y = min(abs(dy), step) * (1 if dy > 0 else -1 if dy < 0 else 0)
                self.y += move_y
                step -= abs(move_y)
                self.distance_travelled += remaining - step
                remaining = 0
        return remaining

    def _accept_order(self, order, tick: int) -> None:
        """Transition IDLE -> PICKING_UP for the first queued order."""
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        if not order.trace:
            order.trace.append(self.coords)
        self._set_route(order.res_pos)
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self, tick: int) -> None:
        """Transition PICKING_UP -> DELIVERING and plan the customer route."""
        order = self.orders[0]
        self._record("arrived_at_merchant", order.id)
        self.state = STATE_DELIVERING
        order.status = "delivering"
        self._set_route(order.cus_pos)

    def _deliver_to_customer(self, tick: int) -> None:
        """Transition DELIVERING -> IDLE and complete the order."""
        order = self.orders[0]
        if not order.trace or order.trace[-1] != self.coords:
            order.trace.append(self.coords)
        order.complete(tick)
        self.orders.pop(0)
        self.state = STATE_IDLE
        self.route_points = []
        self.special_case = False
        self._record("delivered_to_customer", order.id)

    def _update_trace(self) -> None:
        """Append the current position to the trace of the active order."""
        if self.orders:
            trace = self.orders[0].trace
            if not trace or trace[-1] != self.coords:
                trace.append(self.coords)

    def reset_route(self) -> None:
        """Clear route data and return to IDLE (used for error recovery)."""
        self.state = STATE_IDLE
        self.route_points = []
        self.special_case = False

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance this rider by one tick.

        Consumes up to ``speed`` units of movement, performing state
        transitions and logging them when pickup or delivery happens.
        """
        tick = self._tick()
        remaining = self.speed
        while True:
            if self.state == STATE_IDLE:
                if not self.orders:
                    break
                self._accept_order(self.orders[0], tick)
            if self.route_points:
                if remaining <= 0:
                    break
                remaining = self._follow_route(remaining)
                if self.route_points:
                    break
            if self.state == STATE_PICKING_UP:
                self._arrive_at_merchant(tick)
            elif self.state == STATE_DELIVERING:
                self._deliver_to_customer(tick)
            else:
                break
        self._update_trace()

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
            f"state={self.state_name}, orders={len(self.orders)})"
        )
