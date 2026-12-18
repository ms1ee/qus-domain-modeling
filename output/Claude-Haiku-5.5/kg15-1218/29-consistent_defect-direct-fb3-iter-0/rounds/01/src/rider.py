"""Rider model: movement, state transitions and event logging.

Rider state machine:
    IDLE (0) -> PICKING_UP (1) when an order is activated
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant
    DELIVERING (2) -> PICKING_UP (1) on delivery when another order waits,
                   otherwise -> IDLE (0)
"""

import logging

import globalvar
from path_planner import PathPlanner, is_on_intersection

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

DEFAULT_SPEED = 10
SPAWN_X = 400
SPAWN_Y = 400
MAX_WAIT_TICKS = 2

ACTIVATABLE_STATUSES = ("pending", "assigned")


def _now():
    """Return the current simulated tick."""
    return globalvar.get_value("tick", 0)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: One of IDLE, PICKING_UP or DELIVERING.
        orders: All orders assigned to this rider, including completed ones.
        special_case: True while the rider waits for a blocked street point.
        path: Remaining waypoints of the current route.
        current_order: Order currently being served, or None.
        log: List of dict entries with keys ``event``, ``order_id``, ``time``,
            ``rider_id``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id, x=SPAWN_X, y=SPAWN_Y, speed=DEFAULT_SPEED):
        """Create a rider on a street.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (default 400).
            y: Initial y coordinate (default 400).
            speed: Movement speed in units per tick (default 10).
        """
        self.rider_id = rider_id
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.current_order = None
        self.wait_ticks = 0
        self.log = []
        self._planner = PathPlanner()
        self._record("spawn", None)
        logger.info("Rider #%s spawned at (%s, %s)", rider_id, self.x, self.y)

    # ------------------------------------------------------------------
    # Properties and helpers
    # ------------------------------------------------------------------
    @property
    def position(self):
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def location(self):
        """Current ``(x, y)`` location (alias of ``position``)."""
        return (self.x, self.y)

    @property
    def pos(self):
        """Current ``(x, y)`` position (alias of ``position``)."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self):
        """Return orders that are not yet completed or rejected.

        Returns:
            list: Orders still in progress for this rider.
        """
        return [o for o in self.orders if o.status not in ("completed", "rejected")]

    @property
    def active_order_count(self):
        """Number of orders not yet completed."""
        return len(self.active_orders())

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "time": _now(),
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def _occupied_by_others(self):
        """Return the set of positions occupied by other riders."""
        riders = globalvar.get_value("riders") or []
        return {r.position for r in riders if r is not self}

    def _plan_to(self, goal):
        """Plan a street route from the current position to ``goal``."""
        return self._planner.plan(self.position, goal, self._occupied_by_others())

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def start_next_order(self):
        """Activate the next waiting order if the rider is idle.

        Orders appended to ``orders`` with status ``pending`` or ``assigned``
        are eligible. The first such order becomes the current order.

        Returns:
            bool: True when an order was activated.
        """
        if self.state != IDLE:
            return False
        next_order = next(
            (o for o in self.orders if o.status in ACTIVATABLE_STATUSES), None
        )
        if next_order is None:
            return False
        if next_order.rider_id is None:
            next_order.rider_id = self.rider_id
        self.current_order = next_order
        next_order.status = "picking_up"
        self.state = PICKING_UP
        self.path = self._plan_to(next_order.res_pos)
        self._record("accepted_order", next_order.id)
        logger.info("Rider #%s accepted order #%s", self.rider_id, next_order.id)
        return True

    def _arrive_at_merchant(self):
        """Handle arrival at the restaurant: pick up and head to the customer."""
        order = self.current_order
        order.status = "delivering"
        order.pickup_time = _now()
        self.state = DELIVERING
        self.path = self._plan_to(order.cus_pos)
        self._record("arrived_at_merchant", order.id)
        logger.info("Rider #%s picked up order #%s", self.rider_id, order.id)

    def _deliver(self):
        """Complete the current order and release the rider."""
        order = self.current_order
        now = _now()
        order.status = "completed"
        order.complete_time = now
        order.time_taken = now - order.start_time
        self.state = IDLE
        self.current_order = None
        self.path = []
        self._record("delivered_to_customer", order.id)
        logger.info(
            "Rider #%s delivered order #%s in %s ticks",
            self.rider_id,
            order.id,
            order.time_taken,
        )
        self.start_next_order()

    def _settle(self):
        """Process arrivals for as long as the route is finished."""
        while not self.path and self.state != IDLE:
            if self.state == PICKING_UP:
                self._arrive_at_merchant()
            else:
                self._deliver()

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _advance(self):
        """Move up to ``speed`` units along the current route.

        Before leaving an intersection the rider checks whether the next
        waypoint is held by another rider. It waits up to MAX_WAIT_TICKS to
        avoid a conflict, then proceeds to prevent deadlock.
        """
        remaining = self.speed
        while remaining > 0 and self.path:
            nx, ny = self.path[0]
            if is_on_intersection(self.x, self.y) and (nx, ny) in self._occupied_by_others():
                if self.wait_ticks < MAX_WAIT_TICKS:
                    self.wait_ticks += 1
                    self.special_case = True
                    return
                logger.warning(
                    "Rider #%s forced through blocked point (%s, %s) to avoid deadlock",
                    self.rider_id,
                    nx,
                    ny,
                )
            self.wait_ticks = 0
            self.special_case = False

            dx = nx - self.x
            dy = ny - self.y
            dist = abs(dx) + abs(dy)
            if dist <= remaining:
                self.x, self.y = nx, ny
                self.path.pop(0)
                remaining -= dist
            else:
                moved = 0
                if dx:
                    moved = min(abs(dx), remaining)
                    self.x += moved if dx > 0 else -moved
                left = remaining - moved
                if dy and left > 0:
                    step = min(abs(dy), left)
                    self.y += step if dy > 0 else -step
                remaining = 0

    def move(self):
        """Advance the rider by one tick.

        Activates the next waiting order when idle, moves along the route,
        and performs any pickup or delivery transitions that the movement
        produced. Log entries are written here.
        """
        if self.state == IDLE and not self.start_next_order():
            return
        self._advance()
        self._settle()
