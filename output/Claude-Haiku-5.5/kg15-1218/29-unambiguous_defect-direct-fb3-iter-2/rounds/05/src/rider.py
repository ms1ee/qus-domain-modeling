"""Rider model: state machine, street movement and event logging."""

import logging
from collections import Counter

import config
import globalvar
import grid
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Initial road points. Neither coordinate is a multiple of 100, so none of
# these is an integer-hundreds restaurant/customer point.
SPAWN_POINTS = [
    (150, 250), (350, 450), (550, 150), (750, 650), (250, 750),
    (450, 350), (650, 550), (50, 350), (350, 150), (750, 250),
]

# Maximum number of log entries kept per rider (bounds memory use).
LOG_LIMIT = 5000


def _now():
    """Return the current simulated tick (0 when the clock is unset)."""
    return globalvar.get_value("tick") or 0


def occupied_nodes(exclude=None):
    """Count riders standing on street intersections.

    Args:
        exclude: Optional rider to ignore (usually the rider being planned).

    Returns:
        collections.Counter: Mapping ``(x, y) -> number of riders``.
    """
    counts = Counter()
    for other in globalvar.get_value("riders") or []:
        if other is exclude:
            continue
        if other.x % grid.CELL_SIZE == 0 and other.y % grid.CELL_SIZE == 0:
            counts[(other.x, other.y)] += 1
    return counts


def _sign(value):
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class Rider:
    """A delivery rider that moves along streets and serves orders in FIFO order.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current integer coordinates.
        speed: Movement budget in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first entry is the active order.
        special_case: True while moving straight toward a target that is
            directly above/below/beside the rider.
        log: Event dictionaries with keys ``event``, ``order_id``, ``tick``,
            ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id):
        """Create a rider on a road point.

        Args:
            rider_id: Non-negative integer identifier.

        Raises:
            ValueError: If ``rider_id`` is not a non-negative integer.
        """
        if (not isinstance(rider_id, int) or isinstance(rider_id, bool)
                or rider_id < 0):
            raise ValueError("rider_id must be a non-negative integer")
        self.rider_id = rider_id
        speeds = config.CONFIG["rider_speeds"]
        self.speed = int(speeds[rider_id % len(speeds)])
        spawn_x, spawn_y = SPAWN_POINTS[rider_id % len(SPAWN_POINTS)]
        self.x = spawn_x
        self.y = spawn_y
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.waypoints = []
        self.log = []
        self._planner = PathPlanner()
        self._record("spawn", None)
        logger.info("Rider #%d spawned at (%d,%d) speed=%d",
                    rider_id, self.x, self.y, self.speed)

    @property
    def position(self):
        """Return the current position as ``(x, y)``."""
        return (self.x, self.y)

    @property
    def status_name(self):
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self):
        """Return the active order, or None when the rider has no orders."""
        return self.orders[0] if self.orders else None

    def move(self):
        """Advance the rider by one tick (one unit of simulated time).

        Handles the state transitions Idle -> Picking Up -> Delivering -> Idle
        and records the corresponding log entries.
        """
        if not self.orders:
            if self.state != IDLE:
                self.reset_idle()
            return
        if self.state == IDLE:
            self._accept_order(self.orders[0])
        if self.waypoints:
            self._travel()
        if not self.waypoints:
            self._handle_arrival()

    def reset_idle(self):
        """Force the rider into the idle state and clear the current route."""
        self.state = IDLE
        self.waypoints = []
        self.special_case = False

    def to_dict(self):
        """Return a JSON-serializable description of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
        }

    def _accept_order(self, order):
        """Start serving ``order`` by heading to its restaurant."""
        self.state = PICKING_UP
        order.set_status("picking_up")
        self._record("accepted_order", order.id)
        self._plan_leg(order.res_node)

    def _plan_leg(self, goal):
        """Plan the current leg from the rider's position to ``goal``.

        If the rider is not on a street intersection, it first moves
        horizontally to the nearest vertical street and then along that street
        to the nearest intersection. Each move is axis-aligned.
        """
        prefix = []
        node = PathPlanner.snap(self.position)
        if node != self.position:
            corner = (node[0], self.y)
            if corner != self.position:
                prefix.append(corner)
            if node != corner:
                prefix.append(node)
        start = node
        path = self._planner.plan(start, goal, occupied_nodes(exclude=self))
        self.waypoints = prefix + list(path)
        self.special_case = (len(path) == 1
                             and (start[0] == goal[0] or start[1] == goal[1]))

    def _travel(self):
        """Spend this tick's movement budget along the planned waypoints."""
        budget = self.speed
        while budget > 0 and self.waypoints:
            target_x, target_y = self.waypoints[0]
            dx = target_x - self.x
            dy = target_y - self.y
            step_x = min(budget, abs(dx))
            self.x += _sign(dx) * step_x
            budget -= step_x
            step_y = min(budget, abs(dy))
            self.y += _sign(dy) * step_y
            budget -= step_y
            if (self.x, self.y) == (target_x, target_y):
                self.waypoints.pop(0)

    def _handle_arrival(self):
        """Process reaching the current leg target (restaurant or customer)."""
        if not self.orders:
            self.reset_idle()
            return
        order = self.orders[0]
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.set_status("delivering")
            self._record("arrived_at_merchant", order.id)
            self._plan_leg(order.cus_node)
        elif self.state == DELIVERING:
            self._record("delivered_to_customer", order.id)
            self.orders.pop(0)
            order.complete(_now())
            self.reset_idle()

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order id or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        if len(self.log) > LOG_LIMIT:
            del self.log[: len(self.log) - LOG_LIMIT]
        logger.debug("Rider #%d %s order=%s at (%d,%d)",
                     self.rider_id, event, order_id, self.x, self.y)
