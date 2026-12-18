"""Rider model: state machine, street-based movement and delivery logging.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (en route to the restaurant)
    2 - delivering (en route to the customer)

An order is assigned to a rider by appending it to ``rider.orders``. The
rider accepts the order on its next call to ``move()``.
"""

import logging
from typing import Dict, List, Optional

import globalvar
from path_planner import Point, PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_SPEED = 20
DEFAULT_X = 400
DEFAULT_Y = 400

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

# Orders that the rider still has to serve (queued or in progress).
OPEN_ORDER_STATUSES = ("pending", "assigned", "picking_up", "delivering")
QUEUED_ORDER_STATUSES = ("pending", "assigned")


def _sign(value: int) -> int:
    """Return -1, 0 or 1 depending on the sign of ``value``."""
    return (value > 0) - (value < 0)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: All orders ever assigned, including completed history.
        special_case: True while following a straight-line (special) route.
        log: Chronological list of status-change entries (dicts).
    """

    def __init__(self, rider_id: int, x: int = DEFAULT_X,
                 y: int = DEFAULT_Y, speed: int = DEFAULT_SPEED) -> None:
        """Create a rider at the given position.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (must be on a road).
            y: Initial y coordinate (must be on a road).
            speed: Movement speed in units per tick.
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders: list = []
        self.special_case = False
        self.log: List[Dict] = []
        self._path: List[Point] = []
        self._record(EVENT_SPAWN, None)
        logger.info("Rider #%d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    # ------------------------------------------------------------------ #
    # Basic accessors
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> Point:
        """Return the current position as ``(x, y)``."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def open_orders(self) -> list:
        """Return orders that are assigned but not yet completed."""
        return [o for o in self.orders if o.status in OPEN_ORDER_STATUSES]

    def active_order_count(self) -> int:
        """Return the number of open (not completed) orders."""
        return len(self.open_orders())

    def is_idle(self) -> bool:
        """Return True if the rider has no open orders."""
        return not self.open_orders()

    def current_order(self):
        """Return the order currently being picked up or delivered, if any."""
        for order in self.orders:
            if order.status in ("picking_up", "delivering"):
                return order
        return None

    def _next_queued_order(self):
        """Return the first queued (not yet started) order, if any."""
        for order in self.orders:
            if order.status in QUEUED_ORDER_STATUSES:
                return order
        return None

    # ------------------------------------------------------------------ #
    # Logging
    # ------------------------------------------------------------------ #
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": globalvar.get_value("tick", 0),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider #%d event=%s order=%s", self.rider_id, event, order_id)

    # ------------------------------------------------------------------ #
    # State transitions
    # ------------------------------------------------------------------ #
    def _accept_order(self, order) -> None:
        """Start serving a newly assigned order (idle -> picking up)."""
        if order.rider_id is None:
            order.rider_id = self.rider_id
        order.status = "picking_up"
        self.state = STATE_PICKING_UP
        self._plan_to(order.res_pos)
        self._record(EVENT_ACCEPTED, order.id)
        logger.info("Rider #%d accepted order #%d", self.rider_id, order.id)

    def _on_arrival(self) -> None:
        """Handle reaching the current route target."""
        order = self.current_order()
        if order is None:
            # Consistency fallback: no active order means the rider is idle.
            self.state = STATE_IDLE
            self._path = []
            return
        tick = globalvar.get_value("tick", 0)
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            order.pickup_tick = tick
            self._plan_to(order.cus_pos)
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
            logger.info("Rider #%d picked up order #%d", self.rider_id, order.id)
        elif self.state == STATE_DELIVERING:
            order.complete(tick)
            self.state = STATE_IDLE
            self._path = []
            self._record(EVENT_DELIVERED, order.id)
            logger.info("Rider #%d delivered order #%d", self.rider_id, order.id)

    def _plan_to(self, target: Point) -> None:
        """Compute a street route from the current position to ``target``."""
        self.special_case = PathPlanner.is_straight(self.position, target)
        self._path = PathPlanner.plan(self.position, target)

    # ------------------------------------------------------------------ #
    # Movement
    # ------------------------------------------------------------------ #
    def _yield_to_other_rider(self) -> bool:
        """Return True if this rider must wait this tick to avoid a conflict.

        Conflict avoidance rule: a rider yields when the next waypoint is
        occupied by a moving rider with a *lower* ID. Waiting therefore only
        ever flows toward lower IDs, which rules out circular waits (deadlock).
        """
        next_point = self._path[0]
        for other in globalvar.get_value("riders", []) or []:
            if other is self or other.rider_id > self.rider_id:
                continue
            if other.state != STATE_IDLE and other.position == next_point:
                return True
        return False

    def _advance(self) -> None:
        """Spend this tick's movement budget along the planned route."""
        budget = self.speed
        while budget > 0 and self._path:
            wx, wy = self._path[0]
            dx = wx - self.x
            dy = wy - self.y
            step_x = min(abs(dx), budget)
            self.x += _sign(dx) * step_x
            budget -= step_x
            step_y = min(abs(dy), budget)
            self.y += _sign(dy) * step_y
            budget -= step_y
            if self.x == wx and self.y == wy:
                self._path.pop(0)

    def move(self) -> bool:
        """Advance the rider by one tick.

        Accepts a queued order when idle, moves along the street route, and
        performs pickup/delivery transitions upon arrival.

        Returns:
            True if the rider took part in the tick, False if it stayed idle
            or waited for another rider.
        """
        if self.state == STATE_IDLE:
            queued = self._next_queued_order()
            if queued is None:
                return False
            self._accept_order(queued)
        if self._path and self._yield_to_other_rider():
            return False
        self._advance()
        if not self._path and self.state != STATE_IDLE:
            self._on_arrival()
        return True

    # ------------------------------------------------------------------ #
    # Consistency and serialisation
    # ------------------------------------------------------------------ #
    def check_consistency(self) -> List[str]:
        """Detect and repair inconsistencies between state and orders.

        Returns:
            Descriptions of the issues that were found and repaired.
        """
        issues: List[str] = []
        current = self.current_order()
        if self.state == STATE_IDLE and current is not None:
            issues.append(f"Rider #{self.rider_id} idle with active order; repaired")
            self.state = (STATE_PICKING_UP if current.status == "picking_up"
                          else STATE_DELIVERING)
        elif self.state != STATE_IDLE and current is None:
            issues.append(f"Rider #{self.rider_id} busy without order; reset to idle")
            self.state = STATE_IDLE
            self._path = []
        for order in self.orders:
            if order.rider_id is None:
                order.rider_id = self.rider_id
            elif order.rider_id != self.rider_id:
                issues.append(f"Order #{order.id} rider mismatch; repaired")
                order.rider_id = self.rider_id
        return issues

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
            "log": list(self.log),
        }
