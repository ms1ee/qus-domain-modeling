"""Rider model: state machine, street movement and event log.

State transitions:
    IDLE (0)        -> PICKING_UP (1)  when an assigned order is accepted
    PICKING_UP (1)  -> DELIVERING (2)  when the restaurant is reached
    DELIVERING (2)  -> IDLE (0)        when the customer is reached

Orders are assigned by appending them to ``Rider.orders``. An order is
pending (not yet accepted) while its status is created, waiting or assigned.

Each tick the rider travels exactly ``speed`` units along the street route
(axis-aligned segments between lattice points).

Events written to ``Rider.log``: "spawn", "accepted_order",
"arrived_at_merchant", "delivered_to_customer".
"""

from __future__ import annotations

import logging
import random
from typing import Any

import globalvar
from grid_map import GridMap, MAP_SIZE, Point, is_location, manhattan
from order_model import (STATUS_ASSIGNED, STATUS_CREATED, STATUS_DELIVERING,
                         STATUS_PICKING_UP, STATUS_WAITING, Order)
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up",
               DELIVERING: "delivering"}

DEFAULT_SPEED = 10  # units per tick

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

_PENDING_STATUSES = (STATUS_CREATED, STATUS_WAITING, STATUS_ASSIGNED)


def _spawn_candidates() -> list[Point]:
    """Return interior street points suitable for rider spawning.

    A spawn point lies on exactly one grid line (a street segment, not an
    intersection) and not on the outer boundary of the map.
    """
    points = []
    for x, y in GridMap().road_points():
        if (x % 100 == 0) == (y % 100 == 0):
            continue  # intersection (both on grid lines) or off-grid
        if x in (0, MAP_SIZE) or y in (0, MAP_SIZE):
            continue  # map boundary
        points.append((x, y))
    return points


# Starting points: interior street segments (see _spawn_candidates).
ROAD_POINTS: list[Point] = _spawn_candidates()
_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current integer position (0-800).
        speed: Movement in units per tick.
        state: IDLE, PICKING_UP or DELIVERING.
        orders: Orders assigned to this rider that are not yet completed.
        special_case: True while the rider stands on a restaurant/customer
            cell centre (special location handling).
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider on a random interior street point.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id: int = rider_id
        self.x, self.y = random.choice(ROAD_POINTS)
        self.speed: int = DEFAULT_SPEED
        self.state: int = IDLE
        self.orders: list[Order] = []
        self.special_case: bool = False
        self.log: list[dict[str, Any]] = []
        self._path: list[Point] = []
        self._record(EVENT_SPAWN, None)

    @property
    def position(self) -> Point:
        """Current position as ``(x, y)``."""
        return self.x, self.y

    def distance_to(self, point: Point) -> int:
        """Return the Manhattan distance from the rider to ``point``."""
        return manhattan(self.position, point)

    def pending_order(self) -> Order | None:
        """Return the first assigned order not yet accepted, if any.

        Orders appended to ``orders`` directly are treated as assigned, so the
        status may still be created, waiting or assigned.
        """
        for order in self.orders:
            if order.status in _PENDING_STATUSES:
                return order
        return None

    def current_order(self) -> Order | None:
        """Return the order currently being picked up or delivered."""
        for order in self.orders:
            if order.status in (STATUS_PICKING_UP, STATUS_DELIVERING):
                return order
        return None

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles order acceptance (IDLE -> PICKING_UP), movement of ``speed``
        units along the planned street route, and arrival transitions at the
        restaurant and the customer.
        """
        now = self._now()
        if self.state == IDLE and not self._accept_next_order(now):
            return
        self._advance()
        while self.state != IDLE and not self._path:
            self._arrive(now)

    def repair(self) -> bool:
        """Fix inconsistent state after an exceptional condition.

        Returns:
            True if the rider's state had to be reset.
        """
        self.orders = [o for o in self.orders if o.is_active()]
        if self.state != IDLE and self.current_order() is None:
            self.state = IDLE
            self._path = []
            logger.warning("Rider %s state reset to idle.", self.rider_id)
            return True
        return False

    def _now(self) -> int:
        """Return the current simulated time from the global store."""
        return int(globalvar.get_value("simulated_time", 0) or 0)

    def _record(self, event: str, order_id: int | None,
                now: int | None = None) -> None:
        """Append an entry to the rider's event log."""
        entry = {
            "time": self._now() if now is None else now,
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s", self.rider_id, entry)

    def _accept_next_order(self, now: int) -> bool:
        """Accept the next pending order and start the pickup leg."""
        order = self.pending_order()
        if order is None:
            return False
        if order.rider_id is None:
            order.rider_id = self.rider_id
        order.mark_picking_up()
        self.state = PICKING_UP
        path = _PLANNER.plan_from(self.position, order.restaurant)
        self._path = path if path is not None else []
        self.special_case = is_location(self.x, self.y)
        self._record(EVENT_ACCEPTED, order.id, now)
        return True

    def _advance(self) -> None:
        """Travel exactly ``speed`` units along the planned street route."""
        if not self._path:
            return
        remaining = max(1, int(self.speed))
        order = self.current_order()
        while remaining > 0 and self._path:
            tx, ty = self._path[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                self._path.pop(0)
                continue
            step = min(remaining, dist)
            self.x += ((dx > 0) - (dx < 0)) * step
            self.y += ((dy > 0) - (dy < 0)) * step
            remaining -= step
            if order is not None:
                order.add_distance(step)
            if (self.x, self.y) == (tx, ty):
                self._path.pop(0)
        self.special_case = is_location(self.x, self.y)

    def _arrive(self, now: int) -> None:
        """Handle arrival at the current destination."""
        order = self.current_order()
        if order is None:
            logger.warning("Rider %s arrived with no order.", self.rider_id)
            self.repair()
            return
        if self.state == PICKING_UP:
            order.mark_delivering()
            self.state = DELIVERING
            path = _PLANNER.plan_from(self.position, order.customer)
            self._path = path if path is not None else []
            self._record(EVENT_ARRIVED, order.id, now)
        elif self.state == DELIVERING:
            order.complete(now)
            self.orders.remove(order)
            self.state = IDLE
            self._path = []
            self._record(EVENT_DELIVERED, order.id, now)

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={STATE_NAMES[self.state]}, orders={len(self.orders)})")
