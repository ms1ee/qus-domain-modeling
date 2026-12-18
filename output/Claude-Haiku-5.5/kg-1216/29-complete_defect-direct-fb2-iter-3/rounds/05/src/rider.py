"""Rider model: state machine, grid movement, and event logging.

State transitions:
    IDLE (0) -> PICKING_UP (1) when an order is accepted.
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant.
    DELIVERING (2) -> IDLE (0) on delivery to the customer.
"""

import logging

from globalvar import get_value
from path_planner import PathPlanner, is_aligned

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

DEFAULT_SPEED = 10
DEFAULT_MAX_WAIT_TICKS = 3
SPAWN_POINT = (0, 0)

logger = logging.getLogger(__name__)
_planner = PathPlanner()


def _config(key, default):
    """Return a configuration value, falling back to ``default``."""
    config = get_value("config") or {}
    return config.get(key, default)


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current coordinates. Riders spawn at (0, 0), and moving riders
            can lie between nodes. ``pos``, ``position``, and ``location``
            expose the same coordinate as a tuple.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders. ``orders[0]`` is the active order when the
            rider is not idle. Later entries are queued.
        special_case: True while the rider is on the same row or column as
            its current target, so it moves in a straight line.
        path: Remaining route as a list of points.
        wait_ticks: Ticks spent yielding to a blocking rider.
        log: List of event dicts with keys ``event``, ``order_id``, ``time``,
            ``x``, ``y``, and ``state``.
    """

    def __init__(self, rider_id):
        """Create an idle rider at the spawn point.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = SPAWN_POINT
        self.speed = int(_config("rider_speed", DEFAULT_SPEED))
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.wait_ticks = 0
        self.log = []
        self._record("spawn", None)
        logger.info("Rider #%d spawned at %s", self.rider_id, self.position)

    @property
    def position(self):
        """Current ``(x, y)`` coordinate."""
        return (self.x, self.y)

    @property
    def pos(self):
        """Alias of ``position``."""
        return self.position

    @property
    def location(self):
        """Alias of ``position``."""
        return self.position

    @property
    def state_name(self):
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def _now(self):
        """Return the current simulation tick."""
        return get_value("tick") or 0

    def _record(self, event, order_id):
        """Append an event entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def move(self):
        """Advance the rider by one tick.

        Accepts the next queued order when idle, moves along the planned path,
        and handles arrival at the restaurant and at the customer.
        """
        if self.state == IDLE:
            if not self.orders:
                return
            self._accept_order()
        if self.path:
            self._step()
        self._resolve_arrivals()

    def _accept_order(self):
        """Start the pickup leg for ``orders[0]`` (IDLE -> PICKING_UP)."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.status = "picking_up"
        self.special_case = is_aligned(self.position, order.res_node)
        self.path = _planner.plan(self.position, order.res_node)
        self._record("accepted_order", order.id)
        logger.info("Rider #%d accepted order #%d", self.rider_id, order.id)

    def _step(self):
        """Move up to ``speed`` units toward the next path point.

        A rider waits while an idle rider occupies the next node, up to
        ``max_wait_ticks``, which prevents deadlock.
        """
        while self.path and self.path[0] == self.position:
            self.path.pop(0)
        if not self.path:
            return
        target = self.path[0]
        max_wait = int(_config("max_wait_ticks", DEFAULT_MAX_WAIT_TICKS))
        if self._target_blocked(target) and self.wait_ticks < max_wait:
            self.wait_ticks += 1
            return
        self.wait_ticks = 0

        dx = target[0] - self.x
        dy = target[1] - self.y
        if dx != 0:
            self.x += max(-self.speed, min(self.speed, dx))
        elif dy != 0:
            self.y += max(-self.speed, min(self.speed, dy))
        if self.position == target:
            self.path.pop(0)

    def _target_blocked(self, target):
        """Return True if an idle rider other than self sits on ``target``."""
        for other in get_value("riders") or []:
            if other is not self and other.state == IDLE and other.position == target:
                return True
        return False

    def _resolve_arrivals(self):
        """Handle arrivals once the current path is exhausted."""
        while not self.path:
            if self.state == PICKING_UP:
                order = self.orders[0]
                self._record("arrived_at_merchant", order.id)
                self.state = DELIVERING
                order.status = "delivering"
                self.special_case = is_aligned(self.position, order.cus_node)
                self.path = _planner.plan(self.position, order.cus_node)
                logger.info("Rider #%d picked up order #%d", self.rider_id, order.id)
            elif self.state == DELIVERING:
                order = self.orders.pop(0)
                self._record("delivered_to_customer", order.id)
                order.complete(self._now())
                self.state = IDLE
                self.special_case = False
                self.path = []
                self.wait_ticks = 0
                logger.info("Rider #%d delivered order #%d", self.rider_id, order.id)
                return
            else:
                return
