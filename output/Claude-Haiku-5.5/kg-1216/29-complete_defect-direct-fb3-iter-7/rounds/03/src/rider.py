"""Rider model: state machine, movement along streets and event logging.

Rider state transitions:
    Idle (0) -> Picking Up (1) when an order is present while idle.
    Picking Up (1) -> Delivering (2) on arrival at the restaurant.
    Delivering (2) -> Idle (0) on delivery, or -> Picking Up (1) if more
    orders are queued.

Orders may be added either through ``accept_order`` or by appending them to
``rider.orders`` directly; ``move`` synchronises the rider with its order list
so that state transitions and log entries always happen during ``move``.
"""

from __future__ import annotations

import logging
from typing import Any

import globalvar
from path_planner import Point, PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while the rider is waiting for a blocked cell.
        waypoints: Remaining route points for the current leg.
        log: List of event dicts with keys "event", "order_id", "tick", "x",
            "y" and "state".
        trail: Recent positions, used for map display.
    """

    def __init__(self, rider_id: int, x: int | None = None, y: int | None = None,
                 speed: int | None = None) -> None:
        """Create a rider at the configured spawn position (default: center of cell 0,0).

        Args:
            rider_id: Unique rider identifier.
            x: Initial x coordinate; defaults to the configured spawn x.
            y: Initial y coordinate; defaults to the configured spawn y.
            speed: Speed in units per tick; defaults to the configured rider speed.

        Raises:
            ValueError: If speed is not positive.
        """
        config = globalvar.get_value("config")
        self.rider_id = int(rider_id)
        self.x = int(x) if x is not None else int(config["rider_spawn_x"])
        self.y = int(y) if y is not None else int(config["rider_spawn_y"])
        self.speed = int(speed) if speed is not None else int(config["rider_speed"])
        if self.speed <= 0:
            raise ValueError("Rider speed must be positive")
        self.state = STATE_IDLE
        self.orders: list[Any] = []
        self.special_case = False
        self.waypoints: list[Point] = []
        self.wait_ticks = 0
        self.trail: list[Point] = [(self.x, self.y)]
        self.log: list[dict[str, Any]] = []
        self._logged_orders: set[int] = set()
        self._log("spawn", None)
        logger.info("Rider %d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    @property
    def position(self) -> Point:
        """Current (x, y) position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def accept_order(self, order: Any) -> None:
        """Append an order to this rider's list and start work if idle.

        Args:
            order: Order object to add.

        Raises:
            ValueError: If the order is already assigned to this rider.
        """
        if order in self.orders:
            raise ValueError(f"Order {order.id} is already assigned to rider {self.rider_id}")
        self.orders.append(order)
        self._sync_orders()
        if self.state == STATE_IDLE:
            self._start_pickup(order)
        logger.info("Rider %d accepted order %d", self.rider_id, order.id)

    def move(self) -> None:
        """Advance this rider by one tick.

        First synchronises with ``orders`` (logging newly accepted orders and
        starting pickup if idle), then moves up to ``speed`` units along the
        planned street route. If the next cell is occupied by another rider,
        the rider waits (setting ``special_case``) for up to ``max_wait_ticks``
        ticks, then proceeds to avoid deadlock. Arriving at the restaurant or
        customer triggers the corresponding state transition and log entry.
        """
        self._sync_orders()
        if not self.orders:
            self.state = STATE_IDLE
            self.waypoints = []
            self.special_case = False
            return
        if self.state == STATE_IDLE:
            self._start_pickup(self.orders[0])

        config = globalvar.get_value("config")
        active = self.orders[0]
        budget = self.speed
        while budget > 0 and self.waypoints:
            target = self.waypoints[0]
            if self.position == target:
                self.waypoints.pop(0)
                continue
            nxt = self._next_cell(target)
            if self._is_blocked(nxt):
                self.wait_ticks += 1
                self.special_case = True
                if self.wait_ticks <= int(config["max_wait_ticks"]):
                    logger.debug("Rider %d waiting at %s", self.rider_id, self.position)
                    break
                logger.warning("Rider %d proceeding after %d ticks of waiting (deadlock avoidance)",
                               self.rider_id, self.wait_ticks)
            self.wait_ticks = 0
            self.special_case = False
            self.x, self.y = nxt
            budget -= 1
            active.distance += 1
            self._record_trail()
            if self.position == target:
                self.waypoints.pop(0)

        if not self.waypoints:
            self._on_arrival()

    def to_dict(self) -> dict[str, Any]:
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

    def _sync_orders(self) -> None:
        """Log an 'accepted_order' event for every order not yet logged."""
        for order in self.orders:
            if order.id not in self._logged_orders:
                self._logged_orders.add(order.id)
                self._log("accepted_order", order.id)

    def _start_pickup(self, order: Any) -> None:
        """Transition from idle to picking up and plan the route to the restaurant."""
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._plan_to(order.res_pos)

    def _plan_to(self, target: Point) -> None:
        """Compute a street-first route from the current position to ``target``."""
        self.waypoints = PathPlanner.plan(self.position, target)
        self.wait_ticks = 0

    def _on_arrival(self) -> None:
        """Handle reaching the end of the current leg."""
        active = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self._log("arrived_at_merchant", active.id)
            self.state = STATE_DELIVERING
            active.status = "delivering"
            self._plan_to(active.cus_pos)
            logger.info("Rider %d arrived at merchant for order %d", self.rider_id, active.id)
        elif self.state == STATE_DELIVERING:
            done = self.orders.pop(0)
            done.complete(int(globalvar.get_value("tick", 0)))
            self._log("delivered_to_customer", done.id)
            if self.orders:
                nxt = self.orders[0]
                self._start_pickup(nxt)
            else:
                self.state = STATE_IDLE
                self.waypoints = []
                self.wait_ticks = 0
            logger.info("Rider %d delivered order %d", self.rider_id, done.id)

    def _next_cell(self, target: Point) -> Point:
        """Return the adjacent cell one unit closer to ``target`` (horizontal first)."""
        tx, ty = target
        if self.x != tx:
            return (self.x + (1 if tx > self.x else -1), self.y)
        return (self.x, self.y + (1 if ty > self.y else -1))

    def _is_blocked(self, cell: Point) -> bool:
        """Return True if another rider currently occupies ``cell``."""
        for other in globalvar.get_value("riders", []) or []:
            if other is not self and other.position == cell:
                return True
        return False

    def _record_trail(self) -> None:
        """Append the current position to the trail, trimming old entries."""
        self.trail.append(self.position)
        max_len = int(globalvar.get_value("config")["max_trail_length"])
        if len(self.trail) > max_len:
            del self.trail[: len(self.trail) - max_len]

    def _log(self, event: str, order_id: int | None) -> None:
        """Record a status-change event with time and location."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": int(globalvar.get_value("tick", 0)),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        max_len = int(globalvar.get_value("config")["max_log_length"])
        if len(self.log) > max_len:
            del self.log[: len(self.log) - max_len]
