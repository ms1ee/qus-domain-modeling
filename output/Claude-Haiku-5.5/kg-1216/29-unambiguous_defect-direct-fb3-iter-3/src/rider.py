"""Rider model: position, state machine, route following and event log.

Rider states:
    0 (IDLE)        available for new orders
    1 (PICKING_UP)  travelling to the restaurant
    2 (DELIVERING)  travelling to the customer

Rider.move() advances the rider by one tick. State transitions and their
log entries happen inside move().
"""

from __future__ import annotations

import logging
from typing import Any, Optional

import config
import globalvar
from grid import CELL_SIZE, GRID_DIMENSION
from path_planner import PathPlanner
from grid import Point

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

MAX_LOG_ENTRIES = 500

_PLANNER = PathPlanner()


def _current_tick() -> int:
    """Return the current simulated tick from the global store (never raises)."""
    try:
        return int(globalvar.get_value("tick", 0) or 0)
    except (TypeError, ValueError):
        return 0


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


def _numeric_id(rider_id: Any) -> int:
    """Return an integer key for ``rider_id`` used for spawn, speed and priority."""
    try:
        return int(rider_id)
    except (TypeError, ValueError):
        return 0


def _road_spawn_points() -> list[Point]:
    """Return the grid cell-center points used as rider starting locations.

    Cell centers follow ``center = (grid // 100) * 100 + 50`` for each axis.
    They are the non-intersection points of the map, so they count as road
    positions and never coincide with restaurant or customer locations.
    """
    return [
        (col * CELL_SIZE + CELL_SIZE // 2, row * CELL_SIZE + CELL_SIZE // 2)
        for row in range(GRID_DIMENSION)
        for col in range(GRID_DIMENSION)
    ]


_ROAD_POINTS = _road_spawn_points()


def _spawn_point(key: int) -> Point:
    """Return a deterministic starting point on a road for a numeric key."""
    return _ROAD_POINTS[(key * 7) % len(_ROAD_POINTS)]


def _speed_for(key: int) -> int:
    """Return a deterministic speed in units/tick within the configured range."""
    low = int(config.PARAMS["min_speed"])
    high = int(config.PARAMS["max_speed"])
    return low + (key * 13) % (high - low + 1)


class Rider:
    """A delivery rider that moves along streets and carries orders.

    Attributes:
        rider_id: Identifier supplied at construction (0 is allowed).
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; index 0 is the active order.
        special_case: True while following a straight (same row/column) route.
        route: Remaining waypoints to the current target.
        log: Event dictionaries with keys "event" and "order_id" (plus
            "tick", "x", "y", "state" and "rider_id").
        distance_travelled: Total units moved over the rider's lifetime.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a road with an initial idle status.

        Args:
            rider_id: Identifier of the rider. Stored as given; non-integer
                values are mapped to a numeric key for spawn and speed.
        """
        self.rider_id = rider_id
        key = _numeric_id(rider_id)
        self.x, self.y = _spawn_point(key)
        self.speed: int = _speed_for(key)
        self.state: int = IDLE
        self.orders: list[Any] = []
        self.special_case: bool = False
        self.route: list[Point] = []
        self.log: list[dict[str, Any]] = []
        self.distance_travelled: int = 0
        self.log_event("spawn")

    # ------------------------------------------------------------------
    # Properties and helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def current_order(self) -> Optional[Any]:
        """Return the order currently being served, or None."""
        return self.orders[0] if self.orders else None

    def has_capacity(self, capacity: int) -> bool:
        """Return True if the rider can accept another order under ``capacity``."""
        return len(self.orders) < capacity

    def log_event(self, event: str, order_id: Optional[int] = None) -> None:
        """Append a status-change entry to the rider's log.

        Trims the oldest entries once the log exceeds MAX_LOG_ENTRIES so that
        long-running simulations do not grow without bound.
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
            }
        )
        overflow = len(self.log) - MAX_LOG_ENTRIES
        if overflow > 0:
            del self.log[:overflow]

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serializable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES.get(self.state, "unknown"),
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }

    def _other_riders(self) -> list["Rider"]:
        """Return all other riders currently registered in the system."""
        riders = globalvar.get_value("riders") or []
        return [rider for rider in riders if rider is not self]

    def _occupied_points(self) -> set[Point]:
        """Return positions currently occupied by other riders."""
        return {rider.position for rider in self._other_riders()}

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Sequence:
            1. If idle with an assigned order, accept it and plan the route
               to the restaurant (logs "accepted_order").
            2. If the route is blocked by a higher-priority rider, wait.
            3. Move up to ``speed`` units along the route.
            4. On reaching the restaurant, log "arrived_at_merchant" and plan
               the continuous route to the customer.
            5. On reaching the customer, log "delivered_to_customer", mark the
               order completed, release it, and return to idle.
        """
        if not self.orders:
            if self.state != IDLE:
                logger.warning(
                    "Rider %s was in state %s without orders; resetting to idle.",
                    self.rider_id,
                    self.state,
                )
                self._reset_to_idle()
            return

        order = self.orders[0]
        if self.state == IDLE:
            self._begin_pickup(order)

        if self.route and self._must_yield():
            return

        self._advance()
        if not self.route:
            self._handle_arrival(order)

    def _begin_pickup(self, order: Any) -> None:
        """Transition from idle to picking up and plan the route to the restaurant."""
        self.state = PICKING_UP
        order.mark_pickup_started()
        self._plan_to(order.res_pos)
        self.log_event("accepted_order", order.id)

    def _plan_to(self, target: Point) -> None:
        """Compute the route from the current position to ``target``."""
        self.route = _PLANNER.plan(self.position, target, self._occupied_points())
        self.special_case = bool(self.route) and (
            self.x == target[0] or self.y == target[1]
        )

    def _must_yield(self) -> bool:
        """Return True if a higher-priority moving rider sits on the next waypoint.

        Only lower-ID riders that are currently moving (have a non-empty route)
        can block this rider. Priority therefore strictly decreases along any
        chain of waiting riders, so circular waits (deadlocks) cannot form.
        """
        next_point = self.route[0]
        my_key = _numeric_id(self.rider_id)
        for other in self._other_riders():
            if _numeric_id(other.rider_id) < my_key and other.route and other.position == next_point:
                return True
        return False

    def _advance(self) -> None:
        """Consume up to ``speed`` units of travel along the current route."""
        remaining = self.speed
        moved_total = 0
        while remaining > 0 and self.route:
            tx, ty = self.route[0]
            dx = tx - self.x
            dy = ty - self.y
            distance = abs(dx) + abs(dy)
            if distance == 0:
                self.route.pop(0)
                continue
            if distance <= remaining:
                moved_total += distance
                self.x, self.y = tx, ty
                remaining -= distance
                self.route.pop(0)
            else:
                # Route legs are axis-aligned, so only one axis moves here.
                step_x = min(abs(dx), remaining)
                self.x += _sign(dx) * step_x
                left = remaining - step_x
                step_y = min(abs(dy), left)
                self.y += _sign(dy) * step_y
                moved = step_x + step_y
                moved_total += moved
                remaining -= moved
        if moved_total:
            self.distance_travelled += moved_total
            if self.orders:
                self.orders[0].distance_travelled += moved_total

    def _handle_arrival(self, order: Any) -> None:
        """Process arrival at the current target (restaurant or customer)."""
        here = self.position
        if self.state == PICKING_UP and here == order.res_pos:
            self.state = DELIVERING
            order.mark_picked_up(_current_tick())
            self._plan_to(order.cus_pos)
            self.log_event("arrived_at_merchant", order.id)
        elif self.state == DELIVERING and here == order.cus_pos:
            order.mark_completed(_current_tick())
            self.orders.pop(0)
            self.log_event("delivered_to_customer", order.id)
            self._reset_to_idle()

    def _reset_to_idle(self) -> None:
        """Return the rider to the idle state and clear the active route."""
        self.state = IDLE
        self.route = []
        self.special_case = False
