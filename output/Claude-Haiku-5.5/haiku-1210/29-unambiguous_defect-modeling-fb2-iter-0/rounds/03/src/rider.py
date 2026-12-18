"""Rider model: state machine, movement along streets, and event logging.

Rider states:
    0 = idle, 1 = picking up (heading to restaurant), 2 = delivering (heading
    to customer).

Event log entries (``Rider.log``) are dictionaries with at least the keys
``event`` and ``order_id``. Events:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer".

Riders may share street segments and intersections. No rider ever waits for
another, so the simulation cannot deadlock.
"""

import logging

import globalvar
from order_model import STATUS_DELIVERING, STATUS_PICKING_UP
from path_planner import COORD_MAX, COORD_MIN, CELL_SIZE, GRID_SIZE, PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Reasonable base speed in map units per tick (100 units per cell).
BASE_SPEED = 10
SPAWN_STRIDE = 11


def _spawn_points():
    """Return the initial road positions for riders.

    A road is a street point (exactly one coordinate is an integer hundred)
    that is not on the outer boundary of the map. Integer-hundred points are
    restaurant/customer locations. Riders spawn at the midpoints of interior
    horizontal streets: ``(gx * 100 + 50, gy * 100)`` for ``gy`` in 1..7.

    Returns:
        List of ``(x, y)`` tuples.
    """
    return [
        (gx * CELL_SIZE + CELL_SIZE // 2, gy * CELL_SIZE)
        for gy in range(1, GRID_SIZE)
        for gx in range(GRID_SIZE)
    ]


def _now():
    """Return the current simulated time from global storage."""
    return globalvar.get_value("simulated_time", 0)


class Rider:
    """A delivery rider that moves on the street grid and serves orders."""

    def __init__(self, rider_id):
        """Create a rider on a road point.

        Args:
            rider_id: Positive unique integer identifier.

        Raises:
            ValueError: If ``rider_id`` is not a positive integer.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) or rider_id <= 0:
            raise ValueError(f"rider_id must be a positive integer, got {rider_id!r}")
        self.rider_id = rider_id
        spots = _spawn_points()
        self.x, self.y = spots[((rider_id - 1) * SPAWN_STRIDE) % len(spots)]
        self.speed = BASE_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.log = []
        self._record("spawn", None)
        logger.info("Rider #%d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    def position(self):
        """Return the current ``(x, y)`` position."""
        return self.x, self.y

    def is_idle(self):
        """Return True when the rider has no state activity and no orders."""
        return self.state == STATE_IDLE and not self.orders

    def state_name(self):
        """Return a human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self):
        """Advance the rider by one tick.

        Handles, in order: starting the next queued order if idle, moving up to
        ``speed`` units along the current route, and processing any arrivals
        (pickup or delivery) reached during this tick.
        """
        if self.state == STATE_IDLE and not self._start_next_order():
            return
        self._advance_along_path()
        while not self.path and self.state != STATE_IDLE:
            self._on_arrival()
            if self.state == STATE_IDLE and not self._start_next_order():
                break

    def _start_next_order(self):
        """Begin pickup for the first queued order when idle.

        Returns:
            True if a new pickup was started, otherwise False.
        """
        if self.state != STATE_IDLE or not self.orders:
            return False
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.status = STATUS_PICKING_UP
        self.path = PathPlanner.plan_route(self.position(), order.restaurant_pos)
        self._update_special_case()
        self._record("accepted_order", order.id)
        return True

    def _on_arrival(self):
        """Handle reaching the current route destination."""
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = STATUS_DELIVERING
            self.path = PathPlanner.plan_route(self.position(), order.customer_pos)
            self._update_special_case()
            self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            order.mark_completed(_now())
            self.orders.pop(0)
            self.state = STATE_IDLE
            self.path = []
            self.special_case = False
            self._record("delivered_to_customer", order.id)

    def _advance_along_path(self):
        """Move along the planned waypoints by at most ``speed`` units."""
        remaining = self.speed
        while remaining > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx == 0 and dy == 0:
                self.path.pop(0)
                continue
            if dx != 0:
                step = min(remaining, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(remaining, abs(dy))
                self.y += step if dy > 0 else -step
            remaining -= step
            if (self.x, self.y) == (tx, ty):
                self.path.pop(0)
        self._update_special_case()

    def _update_special_case(self):
        """Flag when the rider is directly above/below or beside its next target."""
        if not self.path:
            self.special_case = False
            return
        tx, ty = self.path[0]
        self.special_case = self.x == tx or self.y == ty

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        entry = {
            "time": _now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider #%d event %s order %s", self.rider_id, event, order_id)

    def to_dict(self, include_log=False):
        """Return a JSON-serialisable dictionary describing the rider."""
        data = {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
        }
        if include_log:
            data["log"] = list(self.log)
        return data
