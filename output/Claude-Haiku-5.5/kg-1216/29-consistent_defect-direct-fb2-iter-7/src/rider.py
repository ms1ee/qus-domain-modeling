"""Rider model: state machine, movement and order execution.

Rider states:
    0 = idle (available), 1 = picking up (en route to restaurant),
    2 = delivering (en route to customer).

Log events recorded in ``Rider.log``:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer".

Orders are assigned by appending them to ``rider.orders``. The rider picks
up any order in its list that has not been started or completed yet, so
both ``Order.assign_to()`` and direct list appends are supported.

Speed: the ``speed`` attribute holds the initial value (10 units/tick) from
the PRD's initial rider attributes. Movement along streets always advances
``MOVE_SPEED`` (20 units/tick), the fixed movement speed from the PRD's rider
data structure section.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from config import RIDER_SPAWN_X, RIDER_SPAWN_Y, RIDER_SPEED
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Fixed movement speed in units per tick.
MOVE_SPEED = 20

# Order statuses that mean "assigned but not yet started".
_WAITING_STATUSES = ("pending", "assigned")

Point = Tuple[int, int]


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates (spawn at 400, 400).
        speed: Initial speed attribute in units/tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: All orders ever assigned, including completed history.
        special_case: True when the rider is off an intersection.
        current_order: The order currently being served, or ``None``.
        route: Remaining waypoints for the current leg.
        log: Chronological list of status-change entries (dicts).
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the spawn point (400, 400) in idle state.

        Args:
            rider_id: Unique identifier of the rider.
        """
        self.rider_id = rider_id
        self.x = RIDER_SPAWN_X
        self.y = RIDER_SPAWN_Y
        settings = globalvar.get_value("settings") or {}
        self.speed = int(settings.get("rider_speed", RIDER_SPEED))
        self.state = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.current_order: Optional[Order] = None
        self.route: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    def _xy(self) -> Point:
        """Return the internal ``(x, y)`` tuple used for comparisons."""
        return (self.x, self.y)

    @property
    def position(self) -> List[int]:
        """Current location as ``[x, y]``."""
        return [self.x, self.y]

    @property
    def location(self) -> List[int]:
        """Current location as ``[x, y]`` (alias of :attr:`position`)."""
        return [self.x, self.y]

    @property
    def pos(self) -> List[int]:
        """Current location as ``[x, y]`` (short alias of :attr:`position`)."""
        return [self.x, self.y]

    def active_orders(self) -> List[Order]:
        """Return assigned orders that are not yet completed."""
        return [order for order in self.orders if order.status != "completed"]

    def is_available(self) -> bool:
        """Return True if the rider has no active orders."""
        return not self.active_orders()

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a log entry describing a status change.

        Args:
            event: Event name.
            order_id: Related order ID, or ``None``.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": globalvar.get_value("time", 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s order=%s", self.rider_id, event, order_id)

    def _next_assigned(self) -> Optional[Order]:
        """Return the earliest order in the list that has not been started."""
        for order in self.orders:
            if order.status in _WAITING_STATUSES:
                return order
        return None

    def _plan_to(self, goal: Point) -> None:
        """Compute the route to ``goal`` avoiding other riders' positions.

        Args:
            goal: Destination grid point.
        """
        riders = globalvar.get_value("riders") or []
        occupied = {rider._xy() for rider in riders if rider is not self}
        self.route = self._planner.plan(self._xy(), goal, occupied)
        self.special_case = not self._planner.is_intersection(self._xy())

    def _accept(self, order: Order) -> None:
        """Start serving an order: transition Idle -> Picking Up.

        Args:
            order: The order to serve.
        """
        if order.rider_id is None:
            order.rider_id = self.rider_id
        self.current_order = order
        self.state = STATE_PICKING_UP
        self.route = []
        order.status = "picking_up"
        order.record_position(self._xy())
        self._record("accepted_order", order.id)

    def _complete(self, order: Order) -> None:
        """Finish delivery and release the rider, then start the next order.

        Args:
            order: The order just delivered.
        """
        order.complete(globalvar.get_value("time", 0))
        self._record("delivered_to_customer", order.id)
        self.current_order = None
        self.route = []
        self.state = STATE_IDLE
        self.special_case = False
        next_order = self._next_assigned()
        if next_order is not None:
            self._accept(next_order)

    def _advance(self) -> int:
        """Move along the current route by up to ``MOVE_SPEED`` units.

        Returns:
            Number of units actually moved this tick.
        """
        remaining = MOVE_SPEED
        moved = 0
        while remaining > 0 and self.route:
            target_x, target_y = self.route[0]
            dx = target_x - self.x
            dy = target_y - self.y
            distance = abs(dx) + abs(dy)
            if distance == 0:
                self.route.pop(0)
                continue
            step = min(distance, remaining)
            if dx != 0:
                self.x += step if dx > 0 else -step
            else:
                self.y += step if dy > 0 else -step
            remaining -= step
            moved += step
            if step == distance:
                self.route.pop(0)
        return moved

    def _move(self) -> None:
        """Execute one tick of rider logic (state transitions and movement)."""
        if self.state == STATE_IDLE:
            next_order = self._next_assigned()
            if next_order is None:
                return
            self._accept(next_order)

        order = self.current_order
        if order is None:
            return

        target = order.res_pos if self.state == STATE_PICKING_UP else order.cus_pos
        if not self.route and self._xy() != tuple(target):
            self._plan_to(tuple(target))

        moved = self._advance()
        if moved:
            order.distance_travelled += moved
            order.record_position(self._xy())

        if self._xy() != tuple(target):
            return

        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self._record("arrived_at_merchant", order.id)
            self._plan_to(tuple(order.cus_pos))
        else:
            self._complete(order)

    def move(self) -> None:
        """Advance the rider by one tick.

        State transitions and their log entries happen here. Unexpected
        errors are logged and the rider's route is reset so that it is
        re-planned on the next tick (automatic recovery).
        """
        try:
            self._move()
        except Exception:  # noqa: BLE001 - recovery must never stop the simulation
            logger.exception("Rider %s movement failed; resetting route", self.rider_id)
            self.route = []
