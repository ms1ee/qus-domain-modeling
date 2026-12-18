"""Rider model: state machine, street-based movement and event logging.

Rider states:
    0 = idle, 1 = picking up (heading to restaurant),
    2 = delivering (heading to customer).

Log events written to ``rider.log``:
    spawn, accepted_order, arrived_at_merchant, delivered_to_customer.

Riders travel to the restaurant and customer locations exactly as entered
(integer-hundred street intersections), moving along streets.  Riders may
share street cells; movement is never paused for other riders, so no
waiting cycle (deadlock) can form.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

from globalvar import get_value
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

START_X = 435
START_Y = 385
DEFAULT_SPEED = 10
MAX_STEPS_PER_TICK = 100

Point = Tuple[int, int]


def _order_point(order: Any, kind: str) -> Point:
    """Return the ``(x, y)`` location of an order's restaurant or customer.

    The location entered by the user is used when available, so riders
    reach the exact street intersection the order names.

    Args:
        order: Order-like object.
        kind: ``"res"`` for the restaurant, ``"cus"`` for the customer.

    Returns:
        The location as a tuple of integers.
    """
    raw_attr = "raw_res_pos" if kind == "res" else "raw_cus_pos"
    attr = raw_attr if hasattr(order, raw_attr) else (
        "res_pos" if kind == "res" else "cus_pos")
    point = getattr(order, attr)
    return (int(point[0]), int(point[1]))


def _set_order_status(order: Any, status: str) -> None:
    """Set an order's status attribute."""
    setattr(order, "status", status)


def _complete_order(order: Any, tick: int) -> None:
    """Mark an order completed and record its completion time."""
    setattr(order, "status", "completed")
    if hasattr(order, "complete_time"):
        setattr(order, "complete_time", tick)
    if hasattr(order, "time_taken"):
        start = getattr(order, "start_time", 0) or 0
        setattr(order, "time_taken", tick - start)


class Rider:
    """A delivery rider that moves along the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement in map units per tick.
        state: Current state (0, 1 or 2).
        orders: Assigned orders; ``orders[0]`` is the one being served.
        special_case: True while the rider stands off the street grid.
        log: Chronological list of status-change dictionaries.
    """

    def __init__(self, rider_id: int, speed: int = DEFAULT_SPEED) -> None:
        """Create a rider at the default start location.

        Args:
            rider_id: Unique identifier assigned by the system.
            speed: Movement speed in units per tick.
        """
        self.rider_id = rider_id
        self.x = START_X
        self.y = START_Y
        self.speed = speed
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.path: List[Point] = []
        self.target: Optional[Point] = None
        self.completed_count = 0
        self._update_special_case()
        self._record("spawn", None)

    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    def assign_order(self, order: Any) -> None:
        """Append ``order`` to the rider's order list.

        The state transition itself happens on the next ``move()`` call.

        Args:
            order: Order object to assign.
        """
        self.orders.append(order)
        order.assign_to(self.rider_id)

    def planned_route(self) -> List[Point]:
        """Return the waypoints of the rider's remaining multi-stop route.

        Returns:
            Ordered points from the current position through every pending
            restaurant and customer.
        """
        stops: List[Point] = []
        for index, order in enumerate(self.orders):
            if not (index == 0 and self.state == STATE_DELIVERING):
                stops.append(_order_point(order, "res"))
            stops.append(_order_point(order, "cus"))
        return PathPlanner.plan_route(self.position(), stops)

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles idle-to-pickup transitions, travels up to ``speed`` units
        along the planned path, and processes arrivals at restaurants and
        customers immediately when the rider reaches them (state transitions
        and log entries happen here).
        """
        if self.state == STATE_IDLE:
            if not self.orders:
                self._update_special_case()
                return
            self._begin_pickup(self.orders[0])

        remaining = self.speed
        steps = 0
        while self.state != STATE_IDLE and steps < MAX_STEPS_PER_TICK:
            steps += 1
            if not self.path:
                if self.position() == self.target:
                    # Arrival is processed even when no budget is left.
                    self._on_arrival()
                    continue
                if remaining <= 0:
                    break
                self.path = PathPlanner.plan(self.position(), self.target)
                continue
            if remaining <= 0:
                break
            remaining = self._step_towards(self.path[0], remaining)
            if self.position() == self.path[0]:
                self.path.pop(0)
        self._update_special_case()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _begin_pickup(self, order: Any) -> None:
        """Transition to PICKING_UP towards the order's restaurant."""
        self.state = STATE_PICKING_UP
        self.target = _order_point(order, "res")
        self.path = []
        _set_order_status(order, "picking_up")
        self._record("accepted_order", order.id)

    def _on_arrival(self) -> None:
        """Handle reaching the current target (restaurant or customer)."""
        if not self.orders:
            self.state = STATE_IDLE
            self.target = None
            self.path = []
            return
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self._record("arrived_at_merchant", order.id)
            self.state = STATE_DELIVERING
            self.target = _order_point(order, "cus")
            self.path = []
            _set_order_status(order, "delivering")
        elif self.state == STATE_DELIVERING:
            now = get_value("tick") or 0
            _complete_order(order, now)
            self._record("delivered_to_customer", order.id)
            self.orders.pop(0)
            self.completed_count += 1
            history = get_value("order_history")
            if history is not None:
                history.append(order)
            self.path = []
            if self.orders:
                self._begin_pickup(self.orders[0])
            else:
                self.state = STATE_IDLE
                self.target = None

    def _step_towards(self, point: Point, remaining: int) -> int:
        """Move along one axis-aligned segment towards ``point``.

        Args:
            point: Next waypoint.
            remaining: Movement budget for this tick.

        Returns:
            Budget left after moving.
        """
        dx = point[0] - self.x
        dy = point[1] - self.y
        if dx != 0:
            step = min(abs(dx), remaining)
            self.x += step if dx > 0 else -step
            return remaining - step
        if dy != 0:
            step = min(abs(dy), remaining)
            self.y += step if dy > 0 else -step
            return remaining - step
        return remaining

    def _update_special_case(self) -> None:
        """Set the ``special_case`` flag when off the street grid."""
        self.special_case = not PathPlanner.is_on_street(self.position())

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "time": get_value("tick") or 0,
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s (order %s)", self.rider_id, event, order_id)

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={STATE_NAMES.get(self.state, self.state)}, "
                f"orders={len(self.orders)})")
