"""Rider entity: street movement and the pickup/delivery state machine."""

import logging
from typing import Any, Dict, List, Optional, Tuple

from globalvar import get_value, set_value
from path_planner import Point, PathPlanner, access_points, is_street, spawn_points

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

ORDER_INCOME = 120          # revenue credited per delivered order
BLOCK_LIMIT = 2             # ticks a rider waits for an occupied tile
SPEED_CHOICES = (20, 25, 30)  # units per tick
MAX_LOG_ENTRIES = 5000      # bounds memory use on long runs


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier (positive integer).
        x: Current x coordinate (integer, on a street).
        y: Current y coordinate (integer, on a street).
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first entry is the one being served.
        special_case: True while waiting for or passing a blocked tile.
        log: Chronological list of status-change records.
    """

    def __init__(self, rider_id: int, x: Optional[int] = None,
                 y: Optional[int] = None, speed: Optional[int] = None) -> None:
        """Create a rider on a street point.

        Args:
            rider_id: Unique identifier.
            x: Optional starting x; defaults to an intersection.
            y: Optional starting y; defaults to an intersection.
            speed: Optional speed; defaults to a value from SPEED_CHOICES.
        """
        self.rider_id: int = int(rider_id)
        if x is None or y is None:
            spawns = spawn_points()
            x, y = spawns[(self.rider_id - 1) % len(spawns)]
        if not is_street(int(x), int(y)):
            raise ValueError(f"start position ({x}, {y}) is not on a street")
        self.x: int = int(x)
        self.y: int = int(y)
        self.speed: int = int(speed) if speed else SPEED_CHOICES[(self.rider_id - 1) % len(SPEED_CHOICES)]
        self.state: int = IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self.path: List[Point] = []
        self.total_distance: int = 0
        self._blocked_ticks: int = 0
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles state transitions (idle -> picking up -> delivering -> idle),
        log entries, and movement of up to ``speed`` unit steps along streets.
        """
        if self.state == IDLE:
            if not self.orders:
                return
            self._begin_pickup()

        steps = self.speed
        while steps > 0 and self.state != IDLE:
            if not self.path:
                self._handle_arrival()
                continue
            nxt = self.path[0]
            if self._is_occupied(nxt) and self._blocked_ticks < BLOCK_LIMIT:
                # Yield to the rider occupying the next tile.
                self._blocked_ticks += 1
                self.special_case = True
                break
            if self._is_occupied(nxt):
                # Deadlock avoidance: pass through after waiting too long.
                self.special_case = True
            else:
                self.special_case = False
            self._blocked_ticks = 0
            self.x, self.y = nxt
            self.path.pop(0)
            self.total_distance += 1
            steps -= 1
            if self.orders:
                self.orders[0].distance_travelled += 1

    def assign_order(self, order: Any) -> None:
        """Append an order to this rider's list and bind it to the rider.

        Args:
            order: Order instance to assign.
        """
        self.orders.append(order)
        order.assign_to(self.rider_id)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "total_distance": self.total_distance,
            "log": list(self.log),
        }

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _begin_pickup(self) -> None:
        """Start serving the first order: head to the restaurant."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.status = "picking_up"
        self._record("accepted_order", order.id)
        self.path = self._route_to(access_points(order.res_pos))

    def _handle_arrival(self) -> None:
        """Process arrival at the current destination."""
        if not self.orders:
            self._set_idle()
            return
        if self.state == PICKING_UP:
            order = self.orders[0]
            self._record("arrived_at_merchant", order.id)
            self.state = DELIVERING
            order.status = "delivering"
            self.path = self._route_to(access_points(order.cus_pos))
        elif self.state == DELIVERING:
            order = self.orders.pop(0)
            tick = int(get_value("tick", 0))
            order.mark_completed(tick)
            self._record("delivered_to_customer", order.id)
            set_value("funds", int(get_value("funds", 0)) + ORDER_INCOME)
            logger.info("Rider %d completed order %d at tick %d",
                        self.rider_id, order.id, tick)
            if self.orders:
                self._begin_pickup()
            else:
                self._set_idle()

    def _set_idle(self) -> None:
        """Release the rider back to the idle pool."""
        self.state = IDLE
        self.path = []
        self.special_case = False
        self._blocked_ticks = 0

    def _route_to(self, goals: List[Point]) -> List[Point]:
        """Return the remaining waypoints (excluding current position)."""
        path = self._planner.find_path((self.x, self.y), goals)
        if not path:
            logger.error("No route for rider %d from (%d, %d)",
                         self.rider_id, self.x, self.y)
            return []
        return path[1:]

    def _is_occupied(self, point: Point) -> bool:
        """Return True if another rider currently stands on ``point``."""
        for other in get_value("riders", []):
            if other is not self and (other.x, other.y) == point:
                return True
        return False

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change record to the rider log.

        Args:
            event: One of spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer.
            order_id: Related order identifier or None.
        """
        entry = {
            "tick": int(get_value("tick", 0)),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[:len(self.log) - MAX_LOG_ENTRIES]
        logger.debug("Rider %d event %s order %s", self.rider_id, event, order_id)
