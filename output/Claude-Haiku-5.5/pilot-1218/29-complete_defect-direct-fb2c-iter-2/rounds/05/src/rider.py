"""Rider entity: state machine, movement and event logging.

State machine:
    IDLE (0) -> PICKING_UP (1) when the head order is accepted.
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant.
    DELIVERING (2) -> IDLE (0) on delivery (or PICKING_UP for the next order).
"""

import logging
from typing import Any, Dict, List, Optional

import system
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

DEFAULT_SPAWN_X = 435
DEFAULT_SPAWN_Y = 385
DEFAULT_SPEED = 10

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that serves assigned orders in FIFO order."""

    def __init__(self, rider_id: int, x: int = DEFAULT_SPAWN_X,
                 y: int = DEFAULT_SPAWN_Y,
                 speed: Optional[int] = None) -> None:
        """Create a rider at the given position (default: (435, 385)).

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate.
            y: Initial y coordinate.
            speed: Movement speed in units per tick; defaults to the
                configured ``rider_speed`` (10 by default).

        Raises:
            ValueError: If the speed is not positive.
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed) if speed is not None else system.get_param(
            "rider_speed")
        if self.speed <= 0:
            raise ValueError(f"Rider speed must be positive, got {self.speed}")
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.route: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self.wait_ticks = 0
        self.delivered_count = 0
        self.distance_travelled = 0
        self._log("spawn", None)
        logger.debug("Rider #%d spawned at (%d, %d)", self.rider_id,
                     self.x, self.y)

    # ----- helpers -----------------------------------------------------------
    @property
    def position(self) -> Point:
        """Return the current (x, y) position."""
        return (self.x, self.y)

    def _log(self, event: str, order_id: Optional[int]) -> None:
        """Append an entry to the rider's event log."""
        self.log.append({
            "tick": system.SystemManager.current_tick(),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "rider_id": self.rider_id,
        })

    def _set_state(self, state: int) -> None:
        """Set the state enum value."""
        self.state = state

    def _at(self, target: Point) -> bool:
        """Return True if the rider stands on ``target`` with no route left."""
        return self.position == target and not self.route

    def _become_idle(self) -> None:
        """Return the rider to the idle state and clear transient data."""
        self._set_state(STATE_IDLE)
        self.route = []
        self.special_case = False
        self.wait_ticks = 0

    def _start_order(self, order: Any) -> None:
        """Accept the head order: go to the restaurant."""
        order.status = "picking_up"
        order.rider_id = self.rider_id
        self._set_state(STATE_PICKING_UP)
        self._log("accepted_order", getattr(order, "id", None))
        self.route = _PLANNER.plan(self.position, order.res_pos)
        logger.info("Rider #%d accepted order #%s", self.rider_id,
                    getattr(order, "id", None))

    def _arrive_merchant(self, order: Any) -> None:
        """Pick up the food and head for the customer."""
        order.status = "delivering"
        self._set_state(STATE_DELIVERING)
        self._log("arrived_at_merchant", getattr(order, "id", None))
        self.route = _PLANNER.plan(self.position, order.cus_pos)

    def _deliver(self, order: Any) -> None:
        """Complete the head order and start the next one if any."""
        if hasattr(order, "complete"):
            order.complete(system.SystemManager.current_tick())
        else:
            order.status = "completed"
        self.orders.pop(0)
        self.delivered_count += 1
        self._log("delivered_to_customer", getattr(order, "id", None))
        self.route = []
        self.wait_ticks = 0
        if self.orders:
            self._start_order(self.orders[0])
        else:
            self._become_idle()
        logger.info("Rider #%d delivered order #%s", self.rider_id,
                    getattr(order, "id", None))

    def _should_yield(self) -> bool:
        """Decide whether to wait for a busy rider occupying the next point.

        Conflict rule: the rider with the higher ID yields to a busy rider
        with a lower ID standing on its next waypoint. Waiting is bounded
        by ``max_wait_ticks`` so that deadlocks always resolve.
        """
        if not self.route:
            return False
        if self.wait_ticks >= system.get_param("max_wait_ticks"):
            return False
        next_point = self.route[0]
        for other in system.SystemManager.get_riders():
            if other is self:
                continue
            if (other.state != STATE_IDLE and other.position == next_point
                    and other.rider_id < self.rider_id):
                return True
        return False

    def _travel(self, target: Point) -> None:
        """Advance one tick towards ``target`` along the street network."""
        if self._at(target):
            return
        if not self.route:
            self.route = _PLANNER.plan(self.position, target)
            if not self.route:
                return
        if self._should_yield():
            self.wait_ticks += 1
            self.special_case = True
            logger.debug("Rider #%d yielding for conflict", self.rider_id)
            return
        self.wait_ticks = 0
        new_pos, remaining, moved = _PLANNER.advance(
            self.position, self.route, self.speed)
        self.x, self.y = new_pos
        self.route = remaining
        self.distance_travelled += moved
        if self.orders and hasattr(self.orders[0], "distance"):
            self.orders[0].distance += moved
        self.special_case = _PLANNER.is_center(new_pos)

    # ----- public API --------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        An order appended to ``self.orders`` is accepted on the next tick
        (state IDLE -> PICKING_UP). The method also handles arrival at the
        restaurant and delivery to the customer, logging each event.
        """
        if not self.orders:
            if self.state != STATE_IDLE or self.route:
                self._become_idle()
            return

        order = self.orders[0]
        if getattr(order, "status", "created") in ("created", "assigned"):
            self._start_order(order)

        if self.state == STATE_PICKING_UP:
            self._travel(order.res_pos)
            if self._at(order.res_pos):
                self._arrive_merchant(order)
        elif self.state == STATE_DELIVERING:
            self._travel(order.cus_pos)
            if self._at(order.cus_pos):
                self._deliver(order)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [getattr(order, "id", None) for order in self.orders],
            "delivered_count": self.delivered_count,
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }
