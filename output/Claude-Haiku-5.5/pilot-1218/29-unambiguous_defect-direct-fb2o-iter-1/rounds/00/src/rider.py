"""Rider model: state machine, street movement and per-rider event log.

Rider states:
    0 (IDLE): no assigned orders.
    1 (PICKING_UP): driving to the restaurant of ``orders[0]``.
    2 (DELIVERING): driving to the customer of ``orders[0]``.

Each call to ``move()`` advances the rider by one tick (``speed`` units).
Orders are served in FIFO order, which gives a continuous multi-stop route.
"""

import logging
import random
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import GRID_STEP, INTERSECTIONS_PER_AXIS, PathPlanner

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
SPEED_RANGE = (80, 120)

Point = Tuple[int, int]

logger = logging.getLogger(__name__)


def _current_tick() -> int:
    """Return the current simulated tick from the global store."""
    return globalvar.get_value("tick", 0)


def _intersection_points() -> List[Point]:
    """Return every street intersection on the map."""
    return [(i * GRID_STEP, j * GRID_STEP)
            for i in range(INTERSECTIONS_PER_AXIS)
            for j in range(INTERSECTIONS_PER_AXIS)]


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate (0-800).
        y: Current y coordinate (0-800).
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders, served in order.
        special_case: True while the rider is directly above or below its
            current target and approaching it in a straight line.
        path: Remaining intersections on the current leg.
        log: Event entries with keys ``event`` and ``order_id`` (plus tick and
            position details).
    """

    _planner = PathPlanner()

    def __init__(self, rider_id: int, x: Optional[int] = None,
                 y: Optional[int] = None, speed: Optional[int] = None) -> None:
        """Create a rider on a street intersection.

        Args:
            rider_id: Unique identifier.
            x: Optional starting x; a random intersection is used if omitted.
            y: Optional starting y; a random intersection is used if omitted.
            speed: Optional speed; a random value in ``SPEED_RANGE`` if omitted.
        """
        if x is None or y is None:
            x, y = random.choice(_intersection_points())
        self.rider_id: int = rider_id
        self.x: int = int(x)
        self.y: int = int(y)
        self.speed: int = int(speed) if speed else random.randint(*SPEED_RANGE)
        self.state: int = IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.path: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)
        logger.info("Rider %d spawned at (%d, %d), speed %d",
                    self.rider_id, self.x, self.y, self.speed)

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_target(self) -> Optional[Point]:
        """Return the point the rider is currently driving to, if any."""
        if not self.orders:
            return None
        if self.state == PICKING_UP:
            return self.orders[0].res_pos
        if self.state == DELIVERING:
            return self.orders[0].cus_pos
        return None

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order identifier, or None.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def move(self) -> None:
        """Advance the rider by one tick.

        Starts a pickup when an order is waiting, moves along the planned
        route, and handles arrival transitions (pickup, delivery, next order).
        """
        if self.state == IDLE:
            if not self.orders:
                self.special_case = False
                return
            self._start_leg(accepted=True)

        budget = self.speed
        while True:
            if self.path:
                budget = self._travel(budget)
                if self.path:
                    break
            if self.state == IDLE:
                break
            self._on_arrival()
            if self.state == IDLE:
                break
        self._update_special_case()

    def _start_leg(self, accepted: bool) -> None:
        """Begin driving to the restaurant of ``orders[0]``.

        Args:
            accepted: Whether to log an ``accepted_order`` event.
        """
        order = self.orders[0]
        self.state = PICKING_UP
        order.set_status("picking_up")
        self.path = self._planner.plan(self.position, order.res_pos)
        if accepted:
            self._record("accepted_order", order.id)
            logger.info("Rider %d accepted order %d", self.rider_id, order.id)

    def _on_arrival(self) -> None:
        """Handle reaching the current target and set up the next leg."""
        if self.state == PICKING_UP:
            order = self.orders[0]
            self._record("arrived_at_merchant", order.id)
            self.state = DELIVERING
            order.set_status("delivering")
            self.path = self._planner.plan(self.position, order.cus_pos)
            logger.info("Rider %d picked up order %d", self.rider_id, order.id)
        elif self.state == DELIVERING:
            order = self.orders.pop(0)
            order.complete(_current_tick())
            self._record("delivered_to_customer", order.id)
            logger.info("Rider %d delivered order %d", self.rider_id, order.id)
            if self.orders:
                self._start_leg(accepted=True)
            else:
                self.state = IDLE
                self.path = []

    def _travel(self, budget: int) -> int:
        """Move along ``self.path`` using up to ``budget`` units.

        Args:
            budget: Units of movement still available this tick.

        Returns:
            Units of movement left unused.
        """
        while budget > 0 and self.path:
            nx, ny = self.path[0]
            dx = nx - self.x
            dy = ny - self.y
            if dx == 0 and dy == 0:
                self.path.pop(0)
                continue
            step_x = min(abs(dx), budget)
            self.x += step_x * ((dx > 0) - (dx < 0))
            budget -= step_x
            step_y = min(abs(dy), budget)
            self.y += step_y * ((dy > 0) - (dy < 0))
            budget -= step_y
            if (self.x, self.y) == (nx, ny):
                self.path.pop(0)
        return budget

    def _update_special_case(self) -> None:
        """Set ``special_case`` when the rider is directly above/below its target."""
        target = self.current_target()
        self.special_case = (target is not None
                             and target[0] == self.x
                             and target[1] != self.y)

    def route_points(self) -> List[Point]:
        """Return the full planned route for all assigned orders.

        The list starts at the rider's position and contains every
        intersection along the remaining legs, which is used to draw the route
        on the ASCII map and estimate completion time.

        Returns:
            Ordered list of ``(x, y)`` points.
        """
        stops: List[Point] = []
        for index, order in enumerate(self.orders):
            if index == 0 and self.state == DELIVERING:
                stops.append(order.cus_pos)
            else:
                stops.append(order.res_pos)
                stops.append(order.cus_pos)
        points: List[Point] = [self.position]
        cur = self.position
        if self.state != IDLE:
            points.extend(self.path)
            cur = self.path[-1] if self.path else self.position
            stops = stops[1:]
        for stop in stops:
            if cur != stop:
                points.extend(self._planner.plan(cur, stop))
            cur = stop
        return points

    def to_dict(self) -> Dict[str, Any]:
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
