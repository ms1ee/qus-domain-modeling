"""Rider model: state machine, street movement and event logging.

Rider states:
    0 (idle)        -- available; accepts the next assigned order.
    1 (picking up)  -- driving to the restaurant.
    2 (delivering)  -- driving to the customer.

Each call to ``move`` advances the rider by one tick (``speed`` units along
the street network) and performs any state transition that is reached.
Log entries are recorded for: spawn, accepted_order, arrived_at_merchant and
delivered_to_customer.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from pathplanner import GRID_SIZE, PathPlanner, Point, snap_to_lattice

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking_up",
    STATE_DELIVERING: "delivering",
}
MAX_YIELD_TICKS = 3
DEFAULT_RIDER_SPEED = 10

_planner = PathPlanner()


def spawn_position(rider_id: int) -> Point:
    """Return a deterministic starting point on a road for a rider.

    Per the PRD, points at integer hundreds (both coordinates multiples of
    100) are restaurant/customer locations and other points are roads. The
    spawn point lies on a horizontal street (y a multiple of 100, inside the
    map) at an x offset of 50, so x is never an integer hundred and the point
    is not an intersection or a cell centre.
    """
    index = rider_id - 1
    x = 50 + 100 * (index % 8)
    y = 100 * (1 + (index // 8) % 7)
    return x, y


def default_speed(rider_id: int) -> int:
    """Return the speed (units per tick) assigned to a new rider."""
    return DEFAULT_RIDER_SPEED


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (integers, 0-800).
        speed: Distance covered per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; index 0 is the order being served.
        special_case: True while the rider is yielding or waiting.
        log: Event records (dicts with "event" and "order_id" keys).
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider on a street.

        Args:
            rider_id: Unique ID assigned by the system.
        """
        self.rider_id: int = int(rider_id)
        self.x, self.y = spawn_position(self.rider_id)
        self.speed: int = default_speed(self.rider_id)
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.path: List[Point] = []
        self.target: Optional[Point] = None
        self.wait_ticks: int = 0
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Point:
        """Current (x, y) position as a tuple."""
        return self.x, self.y

    @property
    def pos(self) -> Point:
        """Alias of ``position``."""
        return self.x, self.y

    @property
    def location(self) -> Point:
        """Alias of ``position``."""
        return self.x, self.y

    @property
    def current_order(self) -> Optional[Any]:
        """The order being served, or None when the rider has no orders."""
        return self.orders[0] if self.orders else None

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    @staticmethod
    def _now() -> int:
        """Return the current simulated tick."""
        return globalvar.get_value("tick", 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a log entry describing the rider at this moment."""
        entry = {
            "time": self._now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "speed": self.speed,
        }
        self.log.append(entry)
        logger.debug("rider %s: %s order=%s", self.rider_id, event, order_id)

    def _plan_to(self, goal: Point) -> List[Point]:
        """Plan a street route from the rider's position to ``goal``."""
        start = snap_to_lattice(self.x, self.y)
        return _planner.plan(start, goal)

    def _is_occupied(self, x: int, y: int) -> bool:
        """Return True if an idle rider stands on the given point.

        Used to avoid two riders occupying the same point at once. A rider
        that is blocked waits up to ``MAX_YIELD_TICKS`` ticks and then
        proceeds, which prevents deadlock.
        """
        for other in globalvar.get_value("riders", []) or []:
            if other is self:
                continue
            if other.state == STATE_IDLE and other.x == x and other.y == y:
                return True
        return False

    def _reset_to_idle(self) -> None:
        """Return the rider to the idle state with no active route."""
        self.state = STATE_IDLE
        self.target = None
        self.path = []
        self.special_case = False
        self.wait_ticks = 0

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _accept(self, order: Any) -> None:
        """Idle -> picking up: start driving to the restaurant."""
        self.state = STATE_PICKING_UP
        self.target = order.res_pos
        self.path = self._plan_to(self.target)
        order.start_pickup(self._now())
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self, order: Any) -> None:
        """Picking up -> delivering: food collected, drive to the customer."""
        self.state = STATE_DELIVERING
        order.mark_picked_up(self._now())
        self.target = order.cus_pos
        self.path = self._plan_to(self.target)
        self._record("arrived_at_merchant", order.id)

    def _deliver(self, order: Any) -> None:
        """Delivering -> idle: order completed, resource released."""
        self._record("delivered_to_customer", order.id)
        order.complete(self._now())
        if order in self.orders:
            self.orders.remove(order)
        self._reset_to_idle()

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _advance(self) -> None:
        """Move up to ``speed`` units along the planned route.

        A rider never leaves the street network. It stops mid-hop when the
        budget runs out, and it yields when the next point is occupied.
        """
        budget = self.speed
        while budget > 0 and self.path:
            nx, ny = self.path[0]
            dist = abs(nx - self.x) + abs(ny - self.y)
            if dist <= budget:
                if self._is_occupied(nx, ny):
                    if self.wait_ticks < MAX_YIELD_TICKS:
                        self.wait_ticks += 1
                        self.special_case = True
                        return
                self.wait_ticks = 0
                self.special_case = False
                self.x, self.y = nx, ny
                self.path.pop(0)
                budget -= dist
            else:
                step = budget
                if nx != self.x:
                    self.x += step if nx > self.x else -step
                else:
                    self.y += step if ny > self.y else -step
                budget = 0

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the following transitions:
            idle -> picking up when an order is waiting,
            picking up -> delivering on arrival at the restaurant,
            delivering -> idle on arrival at the customer.
        """
        order = self.current_order
        if order is None:
            if self.state != STATE_IDLE:
                logger.warning(
                    "rider %s has state %s without orders; resetting",
                    self.rider_id,
                    self.state,
                )
                self._reset_to_idle()
            return

        if self.target is not None and not self.path:
            if self.position != self.target:
                self.path = self._plan_to(self.target)

        if self.state == STATE_IDLE:
            self._accept(order)

        if self.state == STATE_PICKING_UP:
            self._advance()
            if self.position == self.target:
                self._arrive_at_merchant(order)
        elif self.state == STATE_DELIVERING:
            self._advance()
            if self.position == self.target:
                self._deliver(order)

    def recover(self) -> None:
        """Restore a consistent state after an unexpected error."""
        self.x = min(max(int(self.x), 0), GRID_SIZE)
        self.y = min(max(int(self.y), 0), GRID_SIZE)
        order = self.current_order
        if order is None:
            self._reset_to_idle()
            return
        if self.state == STATE_PICKING_UP:
            self.target = order.res_pos
        elif self.state == STATE_DELIVERING:
            self.target = order.cus_pos
        else:
            self._reset_to_idle()
            return
        self.path = (
            self._plan_to(self.target) if self.position != self.target else []
        )
        logger.info("rider %s recovered into state %s", self.rider_id,
                    self.state)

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

    def __repr__(self) -> str:
        return (
            f"Rider(rider_id={self.rider_id}, pos=({self.x},{self.y}), "
            f"state={self.state_name}, orders={len(self.orders)})"
        )
