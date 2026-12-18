"""Rider model: state machine, movement and event log.

Rider states:
    0 = idle, 1 = picking up (en route to restaurant),
    2 = delivering (en route to customer).

Events recorded in ``Rider.log``:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer".
"""

import logging
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Sequence

import globalvar
from path_planner import MAP_MAX, PathPlanner, Point

LOGGER = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking_up",
    DELIVERING: "delivering",
}

DEFAULT_SPEEDS = (10, 15, 20)
DEFAULT_MAX_WAIT = 2
# Default spawn point: a road point strictly between street lines (neither
# coordinate is a multiple of 100), so it is not a restaurant/customer spot.
DEFAULT_POSITION: Point = (450, 420)


def _now() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("tick", 0) or 0)


class Rider:
    """A delivery rider that serves a queue of orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current grid position.
        speed: Movement in grid units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while following an off-street (block) route.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int, position: Optional[Sequence[int]] = None,
                 speed: Optional[int] = None) -> None:
        """Create a rider.

        Args:
            rider_id: Positive unique integer identifier.
            position: Starting ``(x, y)`` on a road; defaults to ``(450, 420)``.
            speed: Movement speed in units per tick; defaults by id.

        Raises:
            ValueError: On invalid id, position or speed.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) or rider_id < 1:
            raise ValueError("rider_id must be a positive integer")
        self.rider_id = rider_id
        px, py = position if position is not None else DEFAULT_POSITION
        self.x = int(px)
        self.y = int(py)
        if not (0 <= self.x <= MAP_MAX and 0 <= self.y <= MAP_MAX):
            raise ValueError("rider position is outside the map")
        if speed is None:
            speed = DEFAULT_SPEEDS[(rider_id - 1) % len(DEFAULT_SPEEDS)]
        if isinstance(speed, bool) or int(speed) <= 0:
            raise ValueError("rider speed must be a positive integer")
        self.speed = int(speed)
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.path: Deque[Point] = deque()
        self.wait_ticks = 0
        self._planner = PathPlanner()
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def pos(self) -> Point:
        """Alias of :attr:`position`."""
        return self.position

    @property
    def location(self) -> Point:
        """Alias of :attr:`position`."""
        return self.position

    @property
    def coords(self) -> Point:
        """Alias of :attr:`position`."""
        return self.position

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self) -> None:
        """Advance this rider by one tick.

        Handles idle -> picking up on order acceptance, movement along the
        planned route, picking up -> delivering on arrival at the restaurant
        and delivering -> idle (or next order) on delivery.
        """
        if not self.orders:
            if self.state != IDLE:
                self.become_idle()
            return
        if self.state == IDLE:
            self._start_pickup()
        if self.path:
            self._advance()
        if self.path:
            return
        order = self.orders[0]
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.update_status("delivering")
            self._record("arrived_at_merchant", order.id)
            self._plan(order.cus_pos)
        elif self.state == DELIVERING:
            self._complete_active_order()

    def become_idle(self) -> None:
        """Reset the rider to the idle state and clear its route."""
        self.state = IDLE
        self.path = deque()
        self.special_case = False
        self.wait_ticks = 0

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the rider to a JSON-compatible dictionary.

        Returns:
            Dictionary of rider attributes and order ids.
        """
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

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log.

        Args:
            event: Event name.
            order_id: Related order id, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": _now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        LOGGER.debug("Rider %s %s order=%s", self.rider_id, event, order_id)

    def _plan(self, target: Point) -> None:
        """Compute a fresh route from the current position to ``target``.

        Args:
            target: Destination point.
        """
        self.path = deque(self._planner.plan((self.x, self.y), target))
        self.special_case = PathPlanner.is_special_route(self.path)

    def _start_pickup(self) -> None:
        """Accept the active order: switch to picking up and plan the route."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.update_status("picking_up")
        self._record("accepted_order", order.id)
        self._plan(order.res_pos)

    def _complete_active_order(self) -> None:
        """Finish the active order, pay the reward and continue or go idle."""
        tick = _now()
        order = self.orders.pop(0)
        order.mark_completed()
        self._record("delivered_to_customer", order.id)
        reward = int(globalvar.get_value("delivery_reward", 0) or 0)
        funds = int(globalvar.get_value("funds", 0) or 0)
        globalvar.set_value("funds", funds + reward)
        LOGGER.info("Order %s delivered at tick %s by rider %s",
                    order.id, tick, self.rider_id)
        if self.orders:
            self._start_pickup()
        else:
            self.become_idle()

    def _occupied_by_other(self, point: Point) -> bool:
        """Return True if another rider currently stands on ``point``.

        Args:
            point: Grid point to check.

        Returns:
            True when a different rider occupies the point.
        """
        for other in globalvar.get_value("riders", []) or []:
            if other is not self and (other.x, other.y) == point:
                return True
        return False

    def _advance(self) -> None:
        """Move up to ``speed`` unit steps along the planned route.

        Conflict avoidance: if the next point is occupied by another rider,
        this rider waits. After ``max_wait_ticks`` consecutive waits it
        proceeds anyway, which prevents permanent deadlock.
        """
        max_wait = int(globalvar.get_value("max_wait_ticks", DEFAULT_MAX_WAIT)
                       or DEFAULT_MAX_WAIT)
        budget = self.speed
        while self.path and budget > 0:
            nxt = self.path[0]
            if self._occupied_by_other(nxt) and self.wait_ticks < max_wait:
                self.wait_ticks += 1
                LOGGER.debug("Rider %s waiting at %s", self.rider_id, self.position)
                return
            self.wait_ticks = 0
            self.path.popleft()
            self.x, self.y = nxt
            budget -= 1
