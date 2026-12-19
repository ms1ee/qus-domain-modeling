"""Rider model: state machine, route following and event logging.

State machine:

* ``0`` idle: no active stops.
* ``1`` picking up: heading to a restaurant.
* ``2`` delivering: heading to a customer.

Events written to :attr:`Rider.log`: ``spawn``, ``accepted_order``,
``arrived_at_merchant`` and ``delivered_to_customer``.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Set, Tuple

import config
import globalvar
from grid import GridMap, Location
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

KIND_PICKUP = "pickup"
KIND_DELIVERY = "delivery"

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

_GRID = GridMap()
_PLANNER = PathPlanner(_GRID)


@dataclass
class _Waypoint:
    """One step of a rider's queued route.

    Attributes:
        location: Point to reach.
        kind: ``pickup``, ``delivery`` or None for a plain corner.
        order: Order associated with a pickup or delivery stop.
    """

    location: Location
    kind: Optional[str] = None
    order: Any = None


def _current_tick() -> int:
    """Return the current simulation tick from the global store."""
    value = globalvar.get_value("current_tick", 0)
    return int(value) if value is not None else 0


class Rider:
    """A delivery rider who moves along streets and serves orders."""

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a street intersection.

        Args:
            rider_id: Unique identifier issued by the system.
        """
        self.rider_id = int(rider_id)
        spawn = _GRID.spawn_point(self.rider_id)
        self.x: int = spawn.x
        self.y: int = spawn.y
        levels = max(1, int(config.SETTINGS["speed_levels"]))
        self.speed: int = int(
            config.SETTINGS["base_speed"]
            + config.SETTINGS["speed_step"] * (self.rider_id % levels)
        )
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._queue: List[_Waypoint] = []
        self._started: Set[int] = set()
        self._plan_pos: Location = spawn
        self._wait_ticks: int = 0
        self._record(EVENT_SPAWN, None, _current_tick())
        logger.info("rider %d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    @property
    def location(self) -> Location:
        """Current position as a :class:`Location`."""
        return Location(self.x, self.y)

    @property
    def plan_position(self) -> Location:
        """Position where the rider will be after all queued stops."""
        return self._plan_pos

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def pending_waypoints(self) -> List[Location]:
        """Return the locations still queued for this rider."""
        return [wp.location for wp in self._queue]

    def sync_orders(self) -> None:
        """Plan routes for newly assigned orders and log acceptance.

        Each order appended to :attr:`orders` is planned once: the rider goes
        to the restaurant, then to the customer, after any previously queued
        stops.
        """
        tick = _current_tick()
        for order in list(self.orders):
            if order.id in self._started:
                continue
            self._started.add(order.id)
            route = _PLANNER.plan_route(
                self._plan_pos, [order.res_pos, order.cus_pos], self.speed
            )
            pickup_index, delivery_index = route.stop_indices
            for index, location in enumerate(route.waypoints):
                kind = None
                owner = None
                if index == pickup_index:
                    kind, owner = KIND_PICKUP, order
                elif index == delivery_index:
                    kind, owner = KIND_DELIVERY, order
                self._queue.append(_Waypoint(location, kind, owner))
            self._plan_pos = order.cus_pos
            order.distance = route.total_distance
            order.estimated_time = route.estimated_time
            self._refresh_state()
            self._record(EVENT_ACCEPTED, order, tick)
            logger.info("rider %d accepted order %d", self.rider_id, order.id)

    def move(self) -> None:
        """Advance this rider by one tick.

        The rider spends up to ``speed`` units moving along its queued
        route. Arrivals at stops trigger state transitions and log entries.
        A rider blocked by an idle rider waits a limited number of ticks and
        then forces the pass, which resolves deadlocks.
        """
        tick = _current_tick()
        self.sync_orders()
        self.special_case = False
        if not self._queue:
            self._refresh_state()
            return

        budget = self.speed
        while budget > 0 and self._queue:
            waypoint = self._queue[0]
            target = waypoint.location
            if self.location == target:
                self._complete_waypoint(tick)
                continue

            if self.x == target.x and self.y != target.y:
                self.special_case = True

            next_x, next_y, used = self._next_step(target, budget)
            if self._is_blocked(next_x, next_y):
                self._wait_ticks += 1
                self.special_case = True
                if self._wait_ticks <= int(config.SETTINGS["max_wait_ticks"]):
                    break
                logger.warning(
                    "rider %d forced past blocker at (%d, %d)",
                    self.rider_id, next_x, next_y,
                )
            self._wait_ticks = 0
            self.x, self.y = next_x, next_y
            budget -= used
            if self.location == target:
                self._complete_waypoint(tick)
        self._refresh_state()

    def recover(self) -> None:
        """Rebuild the route of every active order after an error."""
        logger.warning("recovering route of rider %d", self.rider_id)
        self._queue.clear()
        self._started.clear()
        self._wait_ticks = 0
        self.special_case = False
        self._plan_pos = self.location
        self._refresh_state()
        self.sync_orders()
        self._refresh_state()

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "pending_waypoints": [loc.to_list() for loc in self.pending_waypoints()],
        }

    def _next_step(self, target: Location, budget: int) -> Tuple[int, int, int]:
        """Compute the position after moving toward ``target``.

        Movement is horizontal first, then vertical, along one axis at a time.

        Returns:
            ``(next_x, next_y, units_used)``.
        """
        if self.x != target.x:
            delta = target.x - self.x
            used = min(budget, abs(delta))
            return self.x + (used if delta > 0 else -used), self.y, used
        delta = target.y - self.y
        used = min(budget, abs(delta))
        return self.x, self.y + (used if delta > 0 else -used), used

    def _is_blocked(self, next_x: int, next_y: int) -> bool:
        """Return True if an idle rider occupies the given point."""
        for other in globalvar.get_value("riders", []) or []:
            if other is self:
                continue
            if other.state == STATE_IDLE and other.x == next_x and other.y == next_y:
                return True
        return False

    def _complete_waypoint(self, tick: int) -> None:
        """Pop the current waypoint and handle any stop it represents."""
        waypoint = self._queue.pop(0)
        if waypoint.kind == KIND_PICKUP:
            self._refresh_state()
            self._record(EVENT_ARRIVED_MERCHANT, waypoint.order, tick)
            logger.info("rider %d arrived at merchant for order %d",
                        self.rider_id, waypoint.order.id)
        elif waypoint.kind == KIND_DELIVERY:
            order = waypoint.order
            order.complete(tick)
            if order in self.orders:
                self.orders.remove(order)
            self._started.discard(order.id)
            funds = int(globalvar.get_value("funds", 0) or 0)
            globalvar.set_value("funds", funds + int(config.SETTINGS["delivery_revenue"]))
            self._refresh_state()
            self._record(EVENT_DELIVERED, order, tick)
            logger.info("rider %d delivered order %d", self.rider_id, order.id)

    def _refresh_state(self) -> None:
        """Derive the state from the next pending stop in the queue."""
        next_stop = next((wp for wp in self._queue if wp.kind is not None), None)
        if next_stop is None:
            self.state = STATE_IDLE
        elif next_stop.kind == KIND_PICKUP:
            self.state = STATE_PICKING_UP
        else:
            self.state = STATE_DELIVERING

    def _record(self, event: str, order: Any, tick: int) -> None:
        """Append an entry to :attr:`log`, trimming to the configured size."""
        self.log.append({
            "tick": tick,
            "rider_id": self.rider_id,
            "event": event,
            "order_id": order.id if order is not None else None,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        limit = int(config.SETTINGS["max_log_entries"])
        if len(self.log) > limit:
            del self.log[: len(self.log) - limit]
