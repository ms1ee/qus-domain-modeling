"""Rider model: street movement, state machine and event logging."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import DEFAULT_PLANNER

Point = Tuple[int, int]

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
SPEED_OPTIONS = (50, 100)
MAX_BLOCKED_TICKS = 3


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first entry is the active one.
        special_case: True when the rider stands off the street grid.
        route: Remaining waypoints for the current leg.
        total_distance: Total distance traveled in units.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider placed on a street.

        Args:
            rider_id: Unique identifier of the rider.
        """
        self.rider_id = rider_id
        self._planner = DEFAULT_PLANNER
        self.x, self.y = self._planner.road_spawn_point(rider_id * 7)
        self.speed = SPEED_OPTIONS[rider_id % len(SPEED_OPTIONS)]
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.route: List[Point] = []
        self.total_distance = 0
        self.log: List[Dict[str, Any]] = []
        self._progress = 0
        self._blocked_ticks = 0
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Current position as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the transitions idle -> picking up (order accepted),
        picking up -> delivering (arrival at restaurant) and
        delivering -> idle (delivery to customer). An accepting rider also
        moves along its route within the same tick. A busy state without
        any assigned order is reset to idle.
        """
        if self.state != IDLE and not self.orders:
            logger.warning("rider %d in state %d without orders; resetting to idle",
                           self.rider_id, self.state)
            self._reset_to_idle()
            return
        if self.state == IDLE:
            if not self.orders:
                return
            self._accept_order(self.orders[0])
        if self.state in (PICKING_UP, DELIVERING):
            if not self.route and not self._at_target():
                self._replan()
            if self.route:
                self._advance()
        if self.state == PICKING_UP and self._at_target():
            self._arrive_at_merchant()
        elif self.state == DELIVERING and self._at_target():
            self._deliver_to_customer()

    def recover(self) -> None:
        """Reset transient movement data after an unexpected error."""
        self.route = []
        self._progress = 0
        self._blocked_ticks = 0
        if self.state != IDLE and not self.orders:
            self.state = IDLE
        logger.warning("rider %d recovered to a consistent state", self.rider_id)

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
            "total_distance": self.total_distance,
        }

    def _now(self) -> int:
        """Return the current simulated time."""
        return globalvar.get_value("time", 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an entry to the rider's event log.

        Args:
            event: Event name, e.g. ``"accepted_order"``.
            order_id: Related order identifier, or None.
        """
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "time": self._now(),
                "x": self.x,
                "y": self.y,
                "state": self.state,
                "rider_id": self.rider_id,
            }
        )

    def _reset_to_idle(self) -> None:
        """Return the rider to idle and clear transient movement data."""
        self.state = IDLE
        self.route = []
        self._progress = 0
        self._blocked_ticks = 0
        self._update_special_case()

    def _current_target(self) -> Optional[Point]:
        """Return the point the rider is heading to, or None if no order."""
        if not self.orders:
            return None
        if self.state == PICKING_UP:
            return self.orders[0].restaurant
        if self.state == DELIVERING:
            return self.orders[0].customer
        return None

    def _at_target(self) -> bool:
        """Return True if the rider stands on its current target."""
        target = self._current_target()
        return target is None or self.position == target

    def _update_special_case(self) -> None:
        """Set ``special_case`` when the rider is off the street grid."""
        self.special_case = not self._planner.is_road(self.position)

    def _replan(self) -> None:
        """Recompute the route to the current target after a disruption."""
        target = self._current_target()
        if target is None:
            return
        self.route = self._planner.find_path(self.position, target)
        if not self.route and not self._at_target():
            logger.warning("rider %d could not reach %s; relocating", self.rider_id, target)
            self.x, self.y = target
            self._update_special_case()

    def _accept_order(self, order: Any) -> None:
        """Transition from idle to picking up and plan the route to the restaurant.

        Args:
            order: The order being accepted (first in the rider's list).
        """
        self.state = PICKING_UP
        order.status = "picking_up"
        self._progress = 0
        self._blocked_ticks = 0
        self.route = self._planner.find_path(self.position, order.restaurant)
        self._record("accepted_order", order.id)
        self._update_special_case()

    def _arrive_at_merchant(self) -> None:
        """Transition from picking up to delivering and plan the customer route."""
        order = self.orders[0]
        self.state = DELIVERING
        order.status = "delivering"
        self._progress = 0
        self._blocked_ticks = 0
        self.route = self._planner.find_path(self.position, order.customer)
        self._record("arrived_at_merchant", order.id)
        self._update_special_case()

    def _deliver_to_customer(self) -> None:
        """Complete the active order and return the rider to idle."""
        order = self.orders.pop(0)
        order.complete(self._now())
        self.state = IDLE
        self.route = []
        self._progress = 0
        self._blocked_ticks = 0
        self._record("delivered_to_customer", order.id)
        self._update_special_case()

    def _is_occupied(self, point: Point) -> bool:
        """Return True if another rider currently stands on ``point``."""
        for other in globalvar.get_value("riders") or []:
            if other is not self and other.position == point:
                return True
        return False

    def _advance(self) -> None:
        """Move along the planned route using the rider's speed.

        Progress accumulates by ``speed`` per tick and is spent one street
        segment at a time. If the next point is occupied, the rider waits
        up to ``MAX_BLOCKED_TICKS`` ticks, after which it proceeds anyway to
        avoid deadlock.
        """
        self._progress += self.speed
        step = self._planner.step
        while self.route and self._progress >= step:
            nxt = self.route[0]
            if self._blocked_ticks < MAX_BLOCKED_TICKS and self._is_occupied(nxt):
                self._blocked_ticks += 1
                break
            self._blocked_ticks = 0
            self.route.pop(0)
            self._progress -= step
            self.x, self.y = nxt
            self.total_distance += step
            if self.orders:
                self.orders[0].distance += step
        if not self.route:
            self._progress = 0
        self._update_special_case()
