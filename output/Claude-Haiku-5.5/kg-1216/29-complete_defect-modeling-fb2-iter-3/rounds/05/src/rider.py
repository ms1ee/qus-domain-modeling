"""Rider entity: state machine, grid movement along planned routes, and event log."""

import logging
from typing import Any, Dict, List, Optional, Set

import globalvar
from config import runtime_config
from grid import Point, cell_index
from path_planner import get_default_planner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

SPAWN_POSITION: Point = (250, 250)
DEFAULT_SPEED = 10


class Rider:
    """A delivery rider that moves across the grid and serves assigned orders.

    Orders are assigned by appending them to ``orders``. Each call to
    ``move()`` advances the rider by one tick and performs any state
    transition that becomes due. Log entries are dictionaries with at least
    the keys ``"event"`` and ``"order_id"``. Events are ``"spawn"``,
    ``"accepted_order"``, ``"arrived_at_merchant"`` and
    ``"delivered_to_customer"``.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the spawn position.

        Args:
            rider_id: Unique identifier assigned by the system manager.
        """
        self.rider_id: int = int(rider_id)
        self.x, self.y = SPAWN_POSITION
        self.speed: int = max(1, int(runtime_config("rider_speed", DEFAULT_SPEED)))
        self.state: int = IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.route: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)
        logger.info("Rider #%d spawned at %s", self.rider_id, self.position)

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` coordinate."""
        return self.x, self.y

    @property
    def is_idle(self) -> bool:
        """True when the rider is available for new work."""
        return self.state == IDLE

    @property
    def status_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self) -> None:
        """Advance the rider by one tick.

        An idle rider with an assigned order starts the pickup leg. The rider
        then travels up to ``speed`` units along its route. Arriving at the
        restaurant starts the delivery leg; arriving at the customer completes
        the order, releases the rider and credits the order fee.
        """
        if self.state == IDLE:
            if not self.orders:
                return
            order = self.orders[0]
            self.state = PICKING_UP
            order.status = "picking_up"
            self._record("accepted_order", order.id)
            self._plan_leg(order.restaurant_pos)

        self._travel()
        while not self.route and self.state != IDLE:
            self._handle_arrival()

    def _handle_arrival(self) -> None:
        """Process arrival at the current leg target."""
        order = self.orders[0]
        now = self._now()
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.mark_picked_up(now)
            self._record("arrived_at_merchant", order.id)
            self._plan_leg(order.customer_pos)
        elif self.state == DELIVERING:
            order.complete(now)
            self.orders.pop(0)
            self.state = IDLE
            self._record("delivered_to_customer", order.id)
            fee = int(runtime_config("order_fee", 100))
            funds = int(globalvar.get_value("funds", 0) or 0)
            globalvar.set_value("funds", funds + fee)
            logger.info("Rider #%d delivered order #%d", self.rider_id, order.id)

    def _plan_leg(self, target: Point) -> None:
        """Plan a route to ``target`` avoiding congested cells where possible.

        Args:
            target: Destination cell center.
        """
        self.special_case = self.x == target[0] or self.y == target[1]
        planner = get_default_planner()
        path = planner.plan(self.position, target, self._occupied_cells())
        self.route = list(path.waypoints)

    def _occupied_cells(self) -> Set[Point]:
        """Return grid cells currently occupied by other riders."""
        riders = globalvar.get_value("riders") or []
        return {cell_index(r.x, r.y) for r in riders if r is not self}

    def _travel(self) -> None:
        """Consume the speed budget moving along the planned waypoints."""
        budget = self.speed
        while self.route and budget > 0:
            wx, wy = self.route[0]
            dx = wx - self.x
            dy = wy - self.y
            if dx == 0 and dy == 0:
                self.route.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
                budget -= step
            if dy != 0 and budget > 0:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
                budget -= step
            if (self.x, self.y) == (wx, wy):
                self.route.pop(0)

    def _now(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("simulated_time", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log.

        Args:
            event: Event name.
            order_id: Related order number, or None.
        """
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "time": self._now(),
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.status_name,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": list(self.log),
        }
