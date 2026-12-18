"""Rider model: state machine, movement along planned routes, and event log."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner, Route

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_SPEED = 10
START_POSITION: Tuple[int, int] = (50, 50)


class Rider:
    """A delivery rider that moves along streets and serves assigned orders.

    Orders are assigned by appending them to ``rider.orders``. The first
    order in the list is served first. State transitions and their log
    entries happen inside :meth:`move`.

    Log events:
        "spawn", "accepted_order", "arrived_at_merchant",
        "delivered_to_customer".
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the grid-center start position.

        Args:
            rider_id: Unique identifier assigned by the system manager.
        """
        config = globalvar.get_value("config") or {}
        self.rider_id = int(rider_id)
        self.x, self.y = START_POSITION
        self.speed = int(config.get("rider_speed", DEFAULT_SPEED))
        self.state = STATE_IDLE
        self.special_case = False
        self.orders: List[Any] = []
        self.route: Optional[Route] = None
        self.log: List[Dict[str, Any]] = []
        self.distance_traveled = 0
        self._path: List[Tuple[int, int]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Properties and helpers
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def current_order(self) -> Optional[Any]:
        """The order currently being served, or None."""
        return self.orders[0] if self.orders else None

    @staticmethod
    def _current_tick() -> int:
        """Return the global simulated tick."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a log entry describing the rider at this moment."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self._current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)

    def _set_path(self, goal: Tuple[int, int]) -> None:
        """Plan a route from the current position to ``goal``.

        Sets ``special_case`` when the goal is directly above/below or beside
        the rider, which means a straight-line move is used.
        """
        start = self.position
        self.special_case = start[0] == goal[0] or start[1] == goal[1]
        self.route = self._planner.plan(start, goal, self.speed)
        self._path = list(self.route.waypoints)

    # ------------------------------------------------------------------ #
    # Movement and state machine
    # ------------------------------------------------------------------ #
    def move(self) -> None:
        """Advance the rider by one tick.

        Idle riders with queued orders start the pickup leg. The rider then
        moves up to ``speed`` units along its route, and arrival handling runs
        whenever the route is exhausted.
        """
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._begin_pickup()

        budget = self.speed
        while budget > 0 and self._path:
            budget = self._advance_towards(self._path[0], budget)

        while not self._path and self.state in (STATE_PICKING_UP, STATE_DELIVERING):
            self._on_arrival()

    def _begin_pickup(self) -> None:
        """Transition Idle -> Picking Up for the first queued order."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.mark_picking_up()
        self._record("accepted_order", order.id)
        self._set_path(order.res_center)

    def _advance_towards(self, target: Tuple[int, int], budget: int) -> int:
        """Move toward ``target`` using at most ``budget`` units.

        Returns the unused budget. The target is popped from the path when it
        is reached. Movement is axis-aligned, horizontal first.
        """
        tx, ty = target
        dx = tx - self.x
        dy = ty - self.y
        dist = abs(dx) + abs(dy)
        if dist <= budget:
            self.distance_traveled += dist
            self.x, self.y = tx, ty
            self._path.pop(0)
            return budget - dist

        remaining = budget
        if dx != 0 and remaining > 0:
            step = min(remaining, abs(dx))
            self.x += step if dx > 0 else -step
            remaining -= step
        if dy != 0 and remaining > 0:
            step = min(remaining, abs(dy))
            self.y += step if dy > 0 else -step
            remaining -= step
        self.distance_traveled += budget - remaining
        return 0

    def _on_arrival(self) -> None:
        """Handle reaching the end of the current leg."""
        if self.state == STATE_PICKING_UP:
            order = self.orders[0]
            self._record("arrived_at_merchant", order.id)
            self.state = STATE_DELIVERING
            order.mark_delivering()
            self._set_path(order.cus_center)
        elif self.state == STATE_DELIVERING:
            order = self.orders.pop(0)
            order.complete(self._current_tick())
            self._record("delivered_to_customer", order.id)
            config = globalvar.get_value("config") or {}
            fee = int(config.get("delivery_fee", 0))
            funds = int(globalvar.get_value("funds", 0) or 0)
            globalvar.set_value("funds", funds + fee)
            self.state = STATE_IDLE
            self.route = None
            self.special_case = False
            self._path = []
            logger.info("Order %d delivered by rider %d", order.id, self.rider_id)

    # ------------------------------------------------------------------ #
    # Serialization
    # ------------------------------------------------------------------ #
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "distance_traveled": self.distance_traveled,
            "log": list(self.log),
        }
