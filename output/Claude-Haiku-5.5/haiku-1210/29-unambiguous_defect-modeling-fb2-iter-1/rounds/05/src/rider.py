"""Rider model: state machine, street-based movement and event logging.

Rider states:
    0 (IDLE): available for new orders.
    1 (PICKING_UP): travelling to the restaurant.
    2 (DELIVERING): travelling to the customer.

Each call to ``move()`` advances the rider by one simulation tick. All
significant status changes are appended to ``rider.log``.
"""

import logging
from collections import deque
from typing import Any, Deque, Dict, List, Optional

from globalvar import get_value
from order_model import Order
from path_planner import DEFAULT_PLANNER, Point

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# A point on the vertical street x = 100 between two intersections: it lies on
# the road network (one coordinate is a multiple of 100) and is not a
# restaurant/customer site (both coordinates are not multiples of 100).
INITIAL_POSITION: Point = (100, 50)
DEFAULT_SPEED = 10
MAX_WAIT_TICKS = 2


def _current_tick() -> int:
    """Return the current simulated tick from the global store."""
    tick = get_value("tick", 0)
    return int(tick) if tick is not None else 0


class Rider:
    """A delivery rider that moves along streets and serves orders."""

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a road point with a reasonable speed.

        The rider starts at ``INITIAL_POSITION`` with ``DEFAULT_SPEED`` units
        per tick, in the idle state, with no orders.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = INITIAL_POSITION
        self.speed: int = DEFAULT_SPEED
        self.state: int = IDLE
        self.orders: List[Order] = []
        self.special_case: bool = False
        self.path: Deque[Point] = deque()
        self.wait_ticks: int = 0
        self.log: List[Dict[str, Any]] = []
        self._log("spawn", None)

    @property
    def position(self) -> Point:
        """Current (x, y) position."""
        return (self.x, self.y)

    def is_free(self) -> bool:
        """Return True if the rider is idle and has no queued orders."""
        return self.state == IDLE and not self.orders

    def _log(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change record to the rider log."""
        entry = {
            "tick": _current_tick(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order=%s) at (%d, %d)",
                     self.rider_id, event, order_id, self.x, self.y)

    def _riders(self) -> List["Rider"]:
        """Return all riders registered in the global store."""
        return get_value("riders") or []

    def _is_blocked(self) -> bool:
        """Return True if another rider occupies the next path point."""
        if not self.path:
            return False
        next_point = self.path[0]
        return any(r is not self and r.position == next_point for r in self._riders())

    def _route_to(self, target: Point) -> Deque[Point]:
        """Build the route from the current position to ``target``.

        If the rider is off the road network, it first moves to the nearest
        intersection as the initial step of the route.
        """
        planner = DEFAULT_PLANNER
        if planner.is_street(self.x, self.y):
            return deque(planner.plan(self.position, target))
        snapped = planner.snap_to_intersection(self.x, self.y)
        return deque([snapped] + planner.plan(snapped, target))

    def _advance(self) -> None:
        """Move up to ``speed`` unit steps along the planned path."""
        for _ in range(self.speed):
            if not self.path:
                break
            self.x, self.y = self.path.popleft()

    def move(self) -> None:
        """Advance the rider by one tick and handle state transitions.

        Transitions:
            IDLE -> PICKING_UP when an order is queued ("accepted_order").
            PICKING_UP -> DELIVERING on reaching the restaurant
                ("arrived_at_merchant").
            DELIVERING -> IDLE on reaching the customer
                ("delivered_to_customer").
        A blocked rider waits up to ``MAX_WAIT_TICKS`` ticks (special case)
        to avoid path conflicts and then proceeds to prevent deadlock.
        """
        tick = _current_tick()

        if self.state == IDLE:
            if not self.orders:
                return
            order = self.orders[0]
            self.state = PICKING_UP
            order.status = "picking_up"
            self.path = self._route_to(order.restaurant)
            self._log("accepted_order", order.id)

        if not self.orders:
            logger.warning("Rider %d in state %d without orders; recovering",
                           self.rider_id, self.state)
            self.recover()
            return

        order = self.orders[0]

        if self.path and self._is_blocked():
            if self.wait_ticks < MAX_WAIT_TICKS:
                self.wait_ticks += 1
                self.special_case = True
                return
            logger.info("Rider %d forcing progress after waiting", self.rider_id)

        self.wait_ticks = 0
        self.special_case = False
        self._advance()

        if self.path:
            return

        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.status = "delivering"
            self._log("arrived_at_merchant", order.id)
            self.path = self._route_to(order.customer)
            if self.path:
                return

        if self.state == DELIVERING and not self.path:
            self._deliver(order, tick)

    def _deliver(self, order: Order, tick: int) -> None:
        """Complete ``order`` and return the rider to the idle state."""
        order.complete(tick)
        if order in self.orders:
            self.orders.remove(order)
        self.state = IDLE
        self.path.clear()
        self.special_case = False
        self.wait_ticks = 0
        self._log("delivered_to_customer", order.id)

    def recover(self) -> None:
        """Restore a consistent state after an unexpected error.

        Riders without orders become idle. Riders with orders re-plan their
        route to the current target.
        """
        self.path.clear()
        self.wait_ticks = 0
        self.special_case = False
        if not self.orders:
            self.state = IDLE
            return
        order = self.orders[0]
        if self.state == IDLE:
            self.state = PICKING_UP
            order.status = "picking_up"
        target = order.customer if self.state == DELIVERING else order.restaurant
        try:
            self.path = self._route_to(target)
        except ValueError:
            logger.exception("Rider %d could not re-plan route", self.rider_id)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "log": self.log,
        }
