"""Rider model: state machine, movement along planned routes and event log."""

import logging

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

MAX_LOG_ENTRIES = 10000

# Default spawn point of a newly created rider: the first street intersection.
DEFAULT_SPAWN_X = 100
DEFAULT_SPAWN_Y = 100


def _current_tick():
    """Return the current simulated tick stored in the global variables."""
    return globalvar.get_value("tick", 0) or 0


class Rider:
    """A delivery rider that moves across the grid and serves orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current integer coordinates.
        speed: Movement in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while the rider is held back to avoid a conflict.
        path: Remaining waypoints of the current leg.
        log: Event dictionaries with keys ``event`` and ``order_id``.
    """

    def __init__(self, rider_id):
        """Create an idle rider at the default spawn point.

        Args:
            rider_id: Positive integer identifier.

        Raises:
            ValueError: If ``rider_id`` is not a positive integer.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) or rider_id < 1:
            raise ValueError(f"rider_id must be a positive integer, got {rider_id!r}")
        self.rider_id = rider_id
        self.x = DEFAULT_SPAWN_X
        self.y = DEFAULT_SPAWN_Y
        self.speed = max(1, int(config.PARAMS["rider_speed"]))
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.wait_ticks = 0
        self.log = []
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current position as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    @position.setter
    def position(self, value):
        """Set the position from an ``(x, y)`` pair."""
        self.x, self.y = int(value[0]), int(value[1])

    @property
    def pos(self):
        """Alias of :attr:`position`."""
        return self.position

    @property
    def location(self):
        """Alias of :attr:`position`."""
        return self.position

    @property
    def coordinates(self):
        """Alias of :attr:`position`."""
        return self.position

    @property
    def current_order(self):
        """Return the active order (first in the list) or None."""
        return self.orders[0] if self.orders else None

    def move(self, occupied=None):
        """Advance the rider by one tick.

        Handles acceptance of a newly assigned order (idle to picking up),
        movement along the current route, arrival at the restaurant (picking
        up to delivering) and delivery to the customer (delivering to idle).

        Args:
            occupied: Optional collection of positions held by other moving
                riders, used for conflict avoidance.

        Returns:
            The completed Order if a delivery finished this tick, else None.
        """
        completed = None
        if self.state == IDLE:
            if not self.orders:
                return None
            self._accept_order(self.orders[0])

        if self.state in (PICKING_UP, DELIVERING):
            if self.path:
                self._advance(occupied or ())
            if not self.path:
                completed = self._on_arrival()
        return completed

    def _accept_order(self, order):
        """Start the pickup leg for ``order``."""
        self.state = PICKING_UP
        self.path = PathPlanner.plan(self.position, order.res_pos)
        self.wait_ticks = 0
        order.status = "picking_up"
        order.accepted_tick = _current_tick()
        self._record("accepted_order", order.id)

    def _on_arrival(self):
        """Handle the end of a route leg.

        Returns:
            The completed Order when a delivery finishes, otherwise None.
        """
        order = self.current_order
        if order is None:
            self.state = IDLE
            self.path = []
            return None

        if self.state == PICKING_UP:
            order.status = "delivering"
            order.picked_up_tick = _current_tick()
            self.state = DELIVERING
            self.path = PathPlanner.plan(self.position, order.cus_pos)
            self._record("arrived_at_merchant", order.id)
            return None

        # DELIVERING: the customer has been reached.
        order.status = "completed"
        order.completed_tick = _current_tick()
        self.orders.pop(0)
        self.state = IDLE
        self.path = []
        self.special_case = False
        self.wait_ticks = 0
        self._record("delivered_to_customer", order.id)
        return order

    def _compute_step(self, speed):
        """Compute the position reached after moving up to ``speed`` units.

        Does not change the rider.

        Returns:
            Tuple ``(new_x, new_y, consumed_waypoints)``.
        """
        x, y = self.x, self.y
        index = 0
        remaining = speed
        while remaining > 0 and index < len(self.path):
            tx, ty = self.path[index]
            dx, dy = tx - x, ty - y
            if dx == 0 and dy == 0:
                index += 1
                continue
            if dx != 0:
                step = min(remaining, abs(dx))
                x += step if dx > 0 else -step
            else:
                step = min(remaining, abs(dy))
                y += step if dy > 0 else -step
            remaining -= step
            if (x, y) == (tx, ty):
                index += 1
        return x, y, index

    def _advance(self, occupied):
        """Move along the route, waiting briefly if the next cell is occupied.

        A rider waits at most ``max_wait_ticks`` ticks for a blocked cell and
        then proceeds, which prevents deadlocks.
        """
        new_x, new_y, consumed = self._compute_step(self.speed)
        target = (new_x, new_y)
        max_wait = int(config.PARAMS["max_wait_ticks"])
        if target != self.position and target in occupied:
            if self.wait_ticks < max_wait:
                self.wait_ticks += 1
                self.special_case = True
                return
        self.x, self.y = new_x, new_y
        del self.path[:consumed]
        self.wait_ticks = 0
        self.special_case = False

    def _record(self, event, order_id):
        """Append an event entry to the rider log."""
        self.log.append({
            "tick": _current_tick(),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[0]
        logger.debug("Rider %d event %s order %s", self.rider_id, event, order_id)

    def to_dict(self):
        """Return a JSON-serialisable description of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES[self.state],
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
        }
