"""Rider model for the food delivery dispatch simulator.

A rider owns a FIFO list of orders; ``orders[0]`` is the active order.  The
state machine is::

    IDLE (0) -> PICKING_UP (1) -> DELIVERING (2) -> IDLE (0)

Each call to :meth:`Rider.move` advances the rider by one tick.  Assigning an
order means appending it to ``rider.orders``; the transition from idle to
picking up is performed on the next tick.
"""

import logging

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

MAX_WAIT_TICKS = 3


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders in FIFO order.
        special_case: True while the rider is yielding to another rider.
        path: Remaining waypoints for the current leg.
        wait_ticks: Consecutive ticks spent yielding.
        total_distance: Total units travelled by this rider.
        log: List of event dictionaries with keys ``event`` and ``order_id``.
    """

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider in the idle state.

        Args:
            rider_id: Unique rider identifier.
            x: Optional initial X coordinate (default from configuration).
            y: Optional initial Y coordinate (default from configuration).
            speed: Optional speed in units per tick (default from configuration).
        """
        self.rider_id = int(rider_id)
        self.x = int(config.setting("spawn_x")) if x is None else int(x)
        self.y = int(config.setting("spawn_y")) if y is None else int(y)
        self.speed = int(config.setting("rider_speed")) if speed is None else int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.wait_ticks = 0
        self.total_distance = 0
        self.log = []
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current position as a tuple ``(x, y)``."""
        return (self.x, self.y)

    def is_idle(self):
        """Return True if the rider is idle and has no queued orders."""
        return self.state == STATE_IDLE and not self.orders

    def state_name(self):
        """Return a human readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def distance_to(self, x, y):
        """Return the Euclidean distance from the rider to a point.

        Args:
            x: Target X coordinate.
            y: Target Y coordinate.

        Returns:
            Euclidean distance.
        """
        return ((self.x - x) ** 2 + (self.y - y) ** 2) ** 0.5

    def _now(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick", 0)

    def _record(self, event, order_id):
        """Append an event to the rider log.

        Args:
            event: Event name.
            order_id: Associated order identifier or None.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _set_path(self, goal):
        """Compute the path from the current position to ``goal``.

        Args:
            goal: Target point ``(x, y)``.
        """
        self.path = PathPlanner.plan((self.x, self.y), goal)[1:]

    def _blocked_by_rider(self):
        """Return True if another active rider occupies the next waypoint.

        A rider yields for at most ``MAX_WAIT_TICKS`` ticks, which prevents
        deadlocks between riders waiting on each other.
        """
        if not self.path or self.wait_ticks >= MAX_WAIT_TICKS:
            return False
        nx, ny = self.path[0]
        if (nx, ny) == (self.x, self.y):
            return False
        for other in globalvar.get_value("riders", []) or []:
            if other is self:
                continue
            if (other.x, other.y) == (nx, ny) and (other.state != STATE_IDLE or other.orders):
                return True
        return False

    def _advance(self, order):
        """Move up to ``speed`` units along the current path.

        Args:
            order: Active order whose travelled distance is updated, or None.
        """
        remaining = self.speed
        moved = 0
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
            moved += step
            if (self.x, self.y) == (tx, ty):
                self.path.pop(0)
        if order is not None:
            order.travelled += moved
        self.total_distance += moved

    def _on_arrival(self, order):
        """Handle arrival at the current destination.

        Args:
            order: Active order.
        """
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.mark_picked_up(self._now())
            self._set_path(order.cus_pos)
            self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            self._complete(order)

    def _complete(self, order):
        """Finish the active order and release the rider.

        Args:
            order: Active order being completed.
        """
        order.complete(self._now())
        if self.orders and self.orders[0] is order:
            self.orders.pop(0)
        else:
            self.orders = [o for o in self.orders if o is not order]
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False
        self._record("delivered_to_customer", order.id)

    def move(self):
        """Advance the rider by one tick.

        Handles the idle-to-picking-up transition when an order is queued,
        movement along the planned path, arrival at the restaurant and
        delivery to the customer.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                self.state = STATE_IDLE
                self.path = []
                self.special_case = False
                self.wait_ticks = 0
            return

        order = self.orders[0]
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            self._set_path(order.res_pos)
            self._record("accepted_order", order.id)

        if self._blocked_by_rider():
            self.special_case = True
            self.wait_ticks += 1
            return

        self.special_case = False
        self.wait_ticks = 0
        self._advance(order)
        if self.path:
            return
        self._on_arrival(order)

    def recover(self):
        """Repair internal state after an unexpected error.

        Completed orders are removed, the state is made consistent with the
        order list and the path is recomputed for the active order.
        """
        self.orders = [o for o in self.orders if o.status != "completed"]
        self.special_case = False
        self.wait_ticks = 0
        if not self.orders:
            self.state = STATE_IDLE
            self.path = []
            return
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
        target = self.orders[0].res_pos if self.state == STATE_PICKING_UP else self.orders[0].cus_pos
        self._set_path(target)

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider.

        Returns:
            Dictionary with rider attributes and event log.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [o.id for o in self.orders],
            "total_distance": self.total_distance,
            "log": list(self.log),
        }

    def __repr__(self):
        return f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), state={self.state})"
