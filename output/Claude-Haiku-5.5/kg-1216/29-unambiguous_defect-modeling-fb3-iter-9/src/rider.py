"""Rider entity: state machine, movement along streets and status logging.

Rider states
------------
0 idle        - available for new orders
1 picking up  - travelling to the restaurant
2 delivering  - travelling to the customer

State transitions are performed inside :meth:`Rider.move`, one step per tick:

* Idle -> Picking up: an assigned order is accepted (event ``accepted_order``).
  The acceptance consumes the tick; movement starts on the following tick.
* Picking up -> Delivering: the restaurant is reached (``arrived_at_merchant``).
* Delivering -> Idle: the customer is reached and the order is completed
  (``delivered_to_customer``).

An order is assigned to a rider by appending it to ``rider.orders``; the rider
accepts any order in its list that has not started yet.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

DEFAULT_RIDER_SPEED = 10
DELIVERY_FEE = 50

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

_NOT_STARTED_STATUSES = ("created", "assigned")
SPAWN_POINT = (400, 400)

Point = Tuple[int, int]

logger = logging.getLogger("dispatch.rider")
_PLANNER = PathPlanner()


def spawn_position(rider_id: int) -> Point:
    """Return the starting point on a road for a new rider.

    Every rider starts at the map centre, which is a street intersection
    (both coordinates are multiples of 100), so it lies on a road.

    Args:
        rider_id: Rider identifier (non-negative integer); unused for placement.
    """
    return SPAWN_POINT


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current integer position.
        speed: Movement budget in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders (pending and active).
        special_case: True while the rider is waiting to avoid a path conflict.
        log: Status change records, each a dict with at least ``event`` and
            ``order_id`` keys.
        path: Remaining waypoints of the current route.
        current_order: Order currently being executed, or None.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a street and log its spawn.

        Args:
            rider_id: Unique non-negative identifier.

        Raises:
            ValueError: If ``rider_id`` is not a non-negative integer.
        """
        if not isinstance(rider_id, int) or isinstance(rider_id, bool) or rider_id < 0:
            raise ValueError("rider_id must be a non-negative integer")
        self.rider_id: int = rider_id
        self.x, self.y = spawn_position(rider_id)
        self.speed: int = DEFAULT_RIDER_SPEED
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self.path: List[Point] = []
        self.current_order: Optional[Any] = None
        self._record("spawn", None, "rider created")

    # ------------------------------------------------------------------ helpers
    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    @staticmethod
    def _current_tick() -> int:
        """Return the simulation tick stored in the global store."""
        value = globalvar.get_value("current_tick")
        return int(value) if value is not None else 0

    def _record(self, event: str, order_id: Optional[int], description: str = "") -> None:
        """Append a status event to the rider log.

        Args:
            event: Event name, e.g. ``accepted_order``.
            order_id: Related order ID or None.
            description: Optional free-text description.
        """
        entry = {
            "time": self._current_tick(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "description": description or self.state_name,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)

    def _plan(self, start: Point, goal: Point) -> List[Point]:
        """Plan a street route from ``start`` to ``goal``."""
        return _PLANNER.plan(start, goal)

    def _is_blocked(self) -> bool:
        """Return True if a lower-ID moving rider shares this exact position.

        Lower IDs always have priority, so waiting chains cannot form a cycle
        and deadlock is impossible.
        """
        riders = globalvar.get_value("riders") or []
        for other in riders:
            if other is self or other.state == STATE_IDLE:
                continue
            if other.rider_id < self.rider_id and other.position == self.position:
                return True
        return False

    # --------------------------------------------------------------- lifecycle
    def _accept_next_order(self) -> bool:
        """Accept the first order that has not started and begin the pickup trip.

        Returns:
            True if an order was accepted, False if none is pending.
        """
        pending = None
        for order in self.orders:
            if order.status in _NOT_STARTED_STATUSES:
                pending = order
                break
        if pending is None:
            return False
        if pending.rider_id is None:
            pending.rider_id = self.rider_id
        if pending.start_time is None:
            pending.start_time = self._current_tick()
        self.current_order = pending
        pending.status = "picking_up"
        self.state = STATE_PICKING_UP
        self.path = self._plan(self.position, pending.restaurant_pos)
        self._record("accepted_order", pending.id, "heading to restaurant")
        return True

    def _handle_arrival(self) -> None:
        """Perform the state transition for reaching the current waypoint goal."""
        order = self.current_order
        if order is None:
            self.state = STATE_IDLE
            self.path = []
            return
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self._record("arrived_at_merchant", order.id, "picked up, heading to customer")
            self.path = self._plan(self.position, order.customer_pos)
        elif self.state == STATE_DELIVERING:
            order.complete(self._current_tick())
            if order in self.orders:
                self.orders.remove(order)
            self.state = STATE_IDLE
            self.current_order = None
            self.path = []
            funds = globalvar.get_value("funds") or 0
            globalvar.set_value("funds", int(funds) + DELIVERY_FEE)
            self._record("delivered_to_customer", order.id, "order completed")

    def _advance(self, budget: int) -> None:
        """Move along the planned waypoints using up to ``budget`` units.

        Movement is axis-aligned along streets; partial moves are resolved
        x-first, then y.

        Args:
            budget: Maximum distance to travel this tick.
        """
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx, dy = tx - self.x, ty - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = tx, ty
                budget -= dist
                self.path.pop(0)
            else:
                step_x = min(abs(dx), budget) * _sign(dx)
                self.x += step_x
                budget -= abs(step_x)
                step_y = min(abs(dy), budget) * _sign(dy)
                self.y += step_y
                budget = 0

    # ------------------------------------------------------------------ public
    def move(self) -> None:
        """Advance the rider by one tick.

        An idle rider that accepts a new order only performs the state
        transition on this tick; movement begins on the next tick. Otherwise
        the rider applies the path-conflict rule, moves along its route and
        processes any arrival state transitions.
        """
        if self.state == STATE_IDLE:
            if self._accept_next_order():
                self.special_case = False
            else:
                self.special_case = False
            return
        if self.current_order is None:
            self.state = STATE_IDLE
            self.path = []
            return
        if self._is_blocked():
            self.special_case = True
            return
        self.special_case = False
        self._advance(self.speed)
        while not self.path and self.state != STATE_IDLE:
            self._handle_arrival()

    def recover(self) -> None:
        """Re-plan the route after an unexpected error to restore consistency."""
        self.special_case = False
        order = self.current_order
        if self.state == STATE_IDLE or order is None:
            self.state = STATE_IDLE
            self.current_order = None
            self.path = []
            return
        target = order.restaurant_pos if self.state == STATE_PICKING_UP else order.customer_pos
        self.path = self._plan(self.position, target)
        self._record("recovered", order.id, "route re-planned after error")

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "log": list(self.log),
        }
