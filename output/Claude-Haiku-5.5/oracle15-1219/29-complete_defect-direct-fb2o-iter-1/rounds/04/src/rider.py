"""Rider model: state machine, street-based movement and event logging.

State transitions:
    IDLE (0) -> PICKING_UP (1) when a new order is assigned.
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant.
    DELIVERING (2) -> IDLE (0) (or PICKING_UP for the next queued order)
        on delivery to the customer.
"""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}
DEFAULT_SPEED = 0  # zero-initialized; the system assigns the configured speed
MAX_WAIT_TICKS = 3
SPAWN_POSITION = (0, 0)  # zero-initialized origin


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier (non-negative integer, counter starts at 0).
        x, y: Current integer position (zero-initialized to (0, 0)).
        speed: Movement budget in units per tick (zero-initialized to 0).
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; index 0 is the order being served.
        special_case: True while moving straight to a target or waiting.
        path: Remaining waypoints (axis-aligned).
        log: Event entries with keys time, event, order_id, x, y, state.
    """

    def __init__(self, rider_id, speed=DEFAULT_SPEED):
        """Create a rider in the idle state at the spawn position.

        Args:
            rider_id: Unique non-negative integer.
            speed: Movement speed in units per tick (non-negative).

        Raises:
            ValueError: If rider_id or speed is negative.
            TypeError: If rider_id is not an integer.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise TypeError(f"rider id must be an integer: {rider_id!r}")
        if rider_id < 0:
            raise ValueError(f"invalid rider id: {rider_id!r}")
        if int(speed) < 0:
            raise ValueError("speed must not be negative")
        self.rider_id = rider_id
        self.x, self.y = SPAWN_POSITION
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.log = []
        self._wait_ticks = 0
        self._aligned_leg = False
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Properties and helpers
    # ------------------------------------------------------------------
    @property
    def position(self):
        """Current (x, y) position."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def _now(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick", 0)

    def _record(self, event, order_id):
        """Append an event entry to the rider log and return it."""
        entry = {
            "time": self._now(),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider #%d %s order=%s", self.rider_id, event, order_id)
        return entry

    def _set_path(self, goal):
        """Plan a route from the current position to ``goal``."""
        start = self.position
        self.path = PathPlanner.plan(start, goal)
        self._aligned_leg = PathPlanner.is_aligned(start, goal)
        self.special_case = self._aligned_leg

    def _drop_reached(self):
        """Remove leading waypoints that equal the current position."""
        while self.path and self.path[0] == self.position:
            self.path.pop(0)

    def _go_idle(self):
        """Return the rider to the idle state with no route."""
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False
        self._wait_ticks = 0

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _begin_pickup(self):
        """Start serving the first queued order (idle -> picking up)."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._set_path(order.res_pos)
        self._record("accepted_order", order.id)

    def _on_arrival(self):
        """Handle reaching the current waypoint destination."""
        if not self.orders:
            self._go_idle()
            return
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self._set_path(order.cus_pos)
            self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            self._record("delivered_to_customer", order.id)
            order.complete()
            self.orders.pop(0)
            self.path = []
            self.special_case = False
            self._wait_ticks = 0
            if self.orders:
                self._begin_pickup()
            else:
                self._go_idle()

    def _settle_arrivals(self):
        """Process zero-length legs (rider already at the target)."""
        while self.state != STATE_IDLE and not self.path:
            self._on_arrival()

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _is_blocked(self):
        """Return True if a stationary rider occupies the next cell.

        Deadlock avoidance: after MAX_WAIT_TICKS of waiting the rider
        proceeds anyway, so two riders facing each other cannot wait forever.
        """
        self._drop_reached()
        if not self.path or self._wait_ticks >= MAX_WAIT_TICKS:
            return False
        tx, ty = self.path[0]
        if tx != self.x:
            nxt = (self.x + (1 if tx > self.x else -1), self.y)
        else:
            nxt = (self.x, self.y + (1 if ty > self.y else -1))
        for other in globalvar.get_value("riders", []) or []:
            if other is self or other.path:
                continue
            if other.position == nxt:
                return True
        return False

    def _advance(self, distance):
        """Move up to ``distance`` units along the planned waypoints."""
        remaining = distance
        self._drop_reached()
        while remaining > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx:
                step = min(abs(dx), remaining)
                self.x += step if dx > 0 else -step
            else:
                step = min(abs(dy), remaining)
                self.y += step if dy > 0 else -step
            remaining -= step
            self._drop_reached()

    def move(self):
        """Advance the rider by one tick.

        Handles order acceptance, movement along streets, waiting for
        blocking riders, and arrival events (which are logged here).
        """
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._begin_pickup()
        self._settle_arrivals()
        if self.state == STATE_IDLE or not self.path:
            return
        if self._is_blocked():
            self._wait_ticks += 1
            self.special_case = True
            return
        self._wait_ticks = 0
        self._advance(self.speed)
        self.special_case = self._aligned_leg
        self._settle_arrivals()

    # ------------------------------------------------------------------
    # Recovery and serialization
    # ------------------------------------------------------------------
    def recover(self):
        """Repair inconsistent state and return a list of issue messages."""
        issues = []
        stale = [o for o in self.orders if o.status == "completed"]
        if stale:
            self.orders = [o for o in self.orders if o.status != "completed"]
            issues.append(
                f"rider #{self.rider_id}: removed {len(stale)} completed order(s)"
            )
        if not 0 <= self.x <= 800 or not 0 <= self.y <= 800:
            self.x = min(max(self.x, 0), 800)
            self.y = min(max(self.y, 0), 800)
            issues.append(f"rider #{self.rider_id}: position clamped to map")
        if self.state != STATE_IDLE and not self.orders:
            self._go_idle()
            issues.append(f"rider #{self.rider_id}: reset to idle without orders")
        elif self.state == STATE_IDLE and self.orders:
            self._begin_pickup()
            issues.append(f"rider #{self.rider_id}: restarted pending order")
        elif self.state != STATE_IDLE and not self.path:
            self._settle_arrivals()
            issues.append(f"rider #{self.rider_id}: re-synchronized route")
        return issues

    def to_dict(self):
        """Return a JSON-serializable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
        }
