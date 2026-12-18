"""Rider model: state machine, street movement, and event logging.

Rider states:
    0 (IDLE): no orders assigned.
    1 (PICKING_UP): travelling to the restaurant.
    2 (DELIVERING): travelling to the customer.
"""

import logging
from typing import Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES: Dict[int, str] = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

# Default starting point: a street segment (not an intersection and not a
# cell center), and a speed of one street unit per tick.
DEFAULT_SPAWN: Tuple[int, int] = (100, 50)
DEFAULT_SPEED = 1
MAX_WAIT_TICKS = 3
# A rider is "near" a restaurant/customer cell center within this
# Manhattan distance (the cell access street is exactly 50 away).
NEAR_RADIUS = 50

Point = Tuple[int, int]


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (on a street when spawned).
        speed: Maximum units (steps) travelled per tick.
        state: One of IDLE, PICKING_UP, DELIVERING.
        orders: Queue of assigned Order objects (served in order).
        special_case: True while the rider is yielding to another rider.
        log: Chronological list of status-change dictionaries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the default street starting point.

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = DEFAULT_SPAWN
        self.speed = DEFAULT_SPEED
        self.state = IDLE
        self.orders: List = []
        self.special_case = False
        self.log: List[dict] = []
        self._path: List[Point] = []
        self._path_target: Optional[Point] = None
        self._wait_ticks = 0
        self._add_log("spawn", None)

    @property
    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @staticmethod
    def _now() -> int:
        """Return the current simulated tick."""
        return globalvar.get_value("time") or 0

    def _add_log(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log.

        Args:
            event: One of "spawn", "accepted_order", "arrived_at_merchant",
                "delivered_to_customer".
            order_id: Related order ID, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %s: %s", self.rider_id, entry)

    def _reset_route(self) -> None:
        """Forget the cached route so it is recomputed on next move."""
        self._path = []
        self._path_target = None

    def _is_near(self, center: Point) -> bool:
        """Return True if the rider is within pickup/drop-off range of a cell center.

        Args:
            center: Restaurant or customer cell center.
        """
        return abs(self.x - center[0]) + abs(self.y - center[1]) <= NEAR_RADIUS

    def _advance(self, budget: int, center: Point) -> int:
        """Take up to ``budget`` steps along the cached path until near ``center``.

        A rider yields (waits) when the next point is occupied by another
        rider. After ``MAX_WAIT_TICKS`` consecutive waits it passes anyway,
        which prevents deadlocks.

        Args:
            budget: Remaining steps available this tick.
            center: Destination cell center used for the "near" check.

        Returns:
            Steps still unused after moving.
        """
        riders = globalvar.get_value("riders") or []
        while budget > 0 and self._path and not self._is_near(center):
            nxt = self._path[0]
            occupied = any(r is not self and r.position == nxt for r in riders)
            if occupied and self._wait_ticks < MAX_WAIT_TICKS:
                self._wait_ticks += 1
                self.special_case = True
                return 0
            self._wait_ticks = 0
            self.special_case = False
            self._path.pop(0)
            self.x, self.y = nxt
            budget -= 1
        return budget

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the full lifecycle: accepting an order (IDLE -> PICKING_UP),
        arriving near the restaurant (-> DELIVERING), delivering to the
        customer (order completed, back to IDLE or next order).
        """
        if not self.orders:
            self.state = IDLE
            self.special_case = False
            self._reset_route()
            return

        if self.state == IDLE:
            self.state = PICKING_UP
            if self.orders[0].status == "assigned":
                self.orders[0].mark_pickup_started()
            self._add_log("accepted_order", self.orders[0].id)

        budget = self.speed
        while self.orders:
            order = self.orders[0]
            if order.picked_up:
                center = order.cus_pos
                target = order.customer_access
            else:
                center = order.res_pos
                target = order.restaurant_access

            if not self._is_near(center):
                if self._path_target != target or not self._path:
                    path = PathPlanner.find_path(self.position, target)
                    if not path:
                        # Fallback: rider is off-street or no street route exists.
                        path = PathPlanner.free_path(self.position, target)
                        logger.info("rider %s using fallback route", self.rider_id)
                    self._path = path
                    self._path_target = target
                budget = self._advance(budget, center)
                if not self._is_near(center):
                    return

            if not order.picked_up:
                order.mark_picked_up()
                self.state = DELIVERING
                self._reset_route()
                self._add_log("arrived_at_merchant", order.id)
                continue

            order.complete(self._now())
            self._add_log("delivered_to_customer", order.id)
            self.orders.pop(0)
            self._reset_route()
            if self.orders:
                self.state = PICKING_UP
                self.orders[0].mark_pickup_started()
                self._add_log("accepted_order", self.orders[0].id)
            else:
                self.state = IDLE
                self.special_case = False
                return

    def planned_route(self) -> Tuple[List[Point], int]:
        """Return the planned street route through all assigned orders.

        Returns:
            Tuple ``(points, total_steps)`` where points are the road points
            visited in order and total_steps is their count.
        """
        points: List[Point] = []
        current = self.position
        for order in self.orders:
            if not order.picked_up:
                leg = PathPlanner.find_path(current, order.restaurant_access)
                points.extend(leg)
                current = order.restaurant_access
            leg = PathPlanner.find_path(current, order.customer_access)
            points.extend(leg)
            current = order.customer_access
        return points, len(points)

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [o.id for o in self.orders],
            "log": list(self.log),
        }
