"""Rider entity: state machine, street-based movement and event logging.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (en route to the restaurant)
    2 - delivering (en route to the customer)

Events written to ``Rider.log``: "spawn", "accepted_order",
"arrived_at_merchant", "delivered_to_customer".
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import Grid, PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_SPEED = 10
SPAWN_POSITION = (400, 400)  # centre of the 800x800 map
MAX_WAIT_TICKS = 2           # bounded waiting prevents deadlocks
LOG_LIMIT = 5000             # bounds memory use during long runs

Point = Tuple[int, int]

_PLANNER = PathPlanner(Grid(8, 8, 100))


class Rider:
    """A delivery rider that moves on the grid and serves assigned orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: Current state (0, 1 or 2).
        orders: Assigned orders; ``orders[0]`` is the one being served.
        special_case: True while moving in a straight line to the target.
        path: Remaining waypoints to the current target.
        log: Chronological list of status-change entries.
    """

    def __init__(self, rider_id: int, speed: Optional[int] = None) -> None:
        """Create an idle rider at the spawn position.

        Args:
            rider_id: Unique rider identifier.
            speed: Speed in units/tick; defaults to the configured rider speed.

        Raises:
            ValueError: If the speed is not positive.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = SPAWN_POSITION
        if speed is None:
            speed = globalvar.get_value("rider_speed", DEFAULT_SPEED)
        self.speed = int(speed)
        if self.speed <= 0:
            raise ValueError("rider speed must be positive")
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.path: List[Point] = []
        self.wait_ticks = 0
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Accessors
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self) -> Optional[Any]:
        """Return the order currently being served, or None."""
        return self.orders[0] if self.orders else None

    def is_consistent(self) -> bool:
        """Check internal state consistency.

        Returns:
            False if a busy rider has no orders, or an idle rider has a path.
        """
        if self.state != STATE_IDLE and not self.orders:
            return False
        if self.state == STATE_IDLE and self.path:
            return False
        return True

    # ------------------------------------------------------------------ #
    # Logging
    # ------------------------------------------------------------------ #
    def _record(self, event: str, order_id: Optional[int], note: str = "") -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "time": int(globalvar.get_value("current_time", 0)),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "note": note,
        }
        self.log.append(entry)
        if len(self.log) > LOG_LIMIT:
            del self.log[: len(self.log) - LOG_LIMIT]
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)

    # ------------------------------------------------------------------ #
    # State transitions
    # ------------------------------------------------------------------ #
    def _target(self) -> Optional[Point]:
        """Return the target of the current phase, if any."""
        order = self.current_order()
        if order is None:
            return None
        if self.state == STATE_DELIVERING:
            return order.customer_pos
        return order.restaurant_pos

    def _reset_idle(self) -> None:
        """Return the rider to the idle state with no route."""
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False
        self.wait_ticks = 0

    def _accept(self, order: Any) -> None:
        """Idle -> picking up: start driving to the restaurant.

        The order is assigned to this rider (appended to ``orders`` if it is
        not already there), the route to the restaurant is planned and the
        "accepted_order" event is logged.
        """
        if order not in self.orders:
            self.orders.append(order)
        self.state = STATE_PICKING_UP
        target = order.restaurant_pos
        self.special_case = _PLANNER.is_special_case(self.position, target)
        self.path = _PLANNER.plan(self.position, target)
        self.wait_ticks = 0
        order.assign_to(self.rider_id)
        self._record("accepted_order", order.id)

    def _reach_target(self) -> None:
        """Handle arrival at the current target (restaurant or customer)."""
        order = self.current_order()
        if order is None:
            self._reset_idle()
            return
        now = int(globalvar.get_value("current_time", 0))
        if self.state == STATE_PICKING_UP:
            order.mark_picked_up(now)
            self.state = STATE_DELIVERING
            self.special_case = _PLANNER.is_special_case(self.position, order.customer_pos)
            self.path = _PLANNER.plan(self.position, order.customer_pos)
            self.wait_ticks = 0
            self._record("arrived_at_merchant", order.id)
            if not self.path:
                self._reach_target()
        elif self.state == STATE_DELIVERING:
            self.orders.pop(0)
            fee = order.complete(now)
            globalvar.set_value("funds", int(globalvar.get_value("funds", 0)) + fee)
            self._record("delivered_to_customer", order.id)
            self._reset_idle()
        else:
            self._reset_idle()

    def recover(self) -> None:
        """Bring the rider back to a consistent state after an error."""
        if not self.orders:
            self._reset_idle()
            logger.warning("Rider %d recovered to idle", self.rider_id)
            return
        if self.state == STATE_IDLE:
            self._accept(self.orders[0])
            return
        target = self._target()
        self.path = _PLANNER.plan(self.position, target) if target else []
        self.wait_ticks = 0
        logger.warning("Rider %d route re-planned during recovery", self.rider_id)

    # ------------------------------------------------------------------ #
    # Movement
    # ------------------------------------------------------------------ #
    def _next_position(self) -> Optional[Point]:
        """Return the position after the next single step, if any."""
        if not self.path:
            return None
        tx, ty = self.path[0]
        dx, dy = tx - self.x, ty - self.y
        if dx != 0:
            step = min(self.speed, abs(dx))
            return (self.x + step if dx > 0 else self.x - step, self.y)
        if dy != 0:
            step = min(self.speed, abs(dy))
            return (self.x, self.y + step if dy > 0 else self.y - step)
        return None

    def _should_yield(self) -> bool:
        """Decide whether to wait one tick to avoid a path conflict.

        A rider yields only to a moving rider with a lower ID that is about to
        occupy the same next position. Because yielding follows a strict ID
        order, circular waiting is impossible. ``MAX_WAIT_TICKS`` bounds any
        remaining wait so the rider can never be blocked indefinitely.
        """
        nxt = self._next_position()
        if nxt is None or nxt == self.position:
            return False
        if self.wait_ticks >= MAX_WAIT_TICKS:
            return False
        for other in globalvar.get_value("riders", []) or []:
            if other is self or other.rider_id == self.rider_id:
                continue
            if other.position == nxt and other.path and other.rider_id < self.rider_id:
                return True
        return False

    def _advance(self) -> None:
        """Spend this tick's movement budget along the planned path."""
        budget = self.speed
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx, dy = tx - self.x, ty - self.y
            if dx == 0 and dy == 0:
                self.path.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            if (self.x, self.y) == (tx, ty):
                self.path.pop(0)

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles idle -> picking up on a new order, movement along the planned
        route, arrival at the restaurant (picking up -> delivering) and arrival
        at the customer (delivering -> idle).
        """
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._accept(self.orders[0])
        if not self.orders:
            self._reset_idle()
            return
        if not self.path:
            self._reach_target()
            return
        if self._should_yield():
            self.wait_ticks += 1
            return
        self.wait_ticks = 0
        self._advance()
        if not self.path:
            self._reach_target()

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "order_ids": [order.id for order in self.orders],
            "special_case": self.special_case,
        }

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
            f"state={self.state_name}, orders={len(self.orders)})"
        )
