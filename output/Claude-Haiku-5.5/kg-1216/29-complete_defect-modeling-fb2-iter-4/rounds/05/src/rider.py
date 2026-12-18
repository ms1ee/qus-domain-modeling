"""Rider entity: state machine, street movement and event logging."""

import logging
from collections import namedtuple

import globalvar
from order_model import (
    STATUS_ASSIGNED,
    STATUS_COMPLETED,
    STATUS_DELIVERING,
    STATUS_PENDING,
    STATUS_PICKING_UP,
)
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

DEFAULT_SPEED = 10
SPAWN_X = 400
SPAWN_Y = 400

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

_planner = PathPlanner()

_PositionBase = namedtuple("_PositionBase", ["x", "y"])


class Position(_PositionBase):
    """Immutable ``(x, y)`` position that can also be called.

    Behaves like a tuple (``pos == (x, y)``, ``pos[0]``) and exposes the
    ``x`` and ``y`` attributes. Calling it returns itself so that code using
    ``rider.position()`` keeps working.
    """

    __slots__ = ()

    def __call__(self):
        """Return the position itself (method-style access)."""
        return self


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Orders currently assigned to this rider (completed orders
            are released from this list).
        special_case: True while heading directly above/below the target.
        path: Remaining waypoints of the current leg.
        current_order: Order currently being executed (None when idle).
        total_distance: Total distance travelled by this rider.
        log: Event dictionaries with keys time, event, order_id, x, y, state.
    """

    def __init__(self, rider_id, speed=DEFAULT_SPEED, x=SPAWN_X, y=SPAWN_Y):
        """Create a rider in the idle state and log its spawn event.

        Args:
            rider_id: Unique integer identifier.
            speed: Movement speed in units per tick (positive integer).
            x: Initial x coordinate.
            y: Initial y coordinate.

        Raises:
            ValueError: If speed is not positive.
        """
        if int(speed) <= 0:
            raise ValueError("rider speed must be positive")
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.current_order = None
        self.total_distance = 0.0
        self.log = []
        self._record("spawn", None)

    @property
    def state_name(self):
        """Human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def position(self):
        """Current position as a ``Position`` (supports ``.x``/``.y``,
        tuple comparison and calling)."""
        return Position(self.x, self.y)

    def active_order_count(self):
        """Return the number of orders that are not yet completed."""
        return sum(1 for order in self.orders
                   if order.status != STATUS_COMPLETED)

    @staticmethod
    def _now():
        """Return the current simulated tick from the global registry."""
        return globalvar.get_value("simulated_time", 0) or 0

    def _record(self, event, order_id):
        """Append a status change entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, ...).
            order_id: Related order id or None.
        """
        entry = {
            "time": self._now(),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s order=%s", self.rider_id, event, order_id)

    def _next_assigned_order(self):
        """Return the earliest order waiting to be started, or None.

        Orders appended directly to ``orders`` may still carry the pending
        status, so both pending and assigned orders are accepted.
        """
        for order in self.orders:
            if order.status in (STATUS_PENDING, STATUS_ASSIGNED):
                return order
        return None

    def _accept_order(self, order, now):
        """Transition from idle to picking up for ``order``.

        Args:
            order: Order to start.
            now: Current tick.
        """
        self.current_order = order
        self.state = STATE_PICKING_UP
        order.set_status(STATUS_PICKING_UP)
        self._record("accepted_order", order.id)
        self.path, self.special_case = _planner.plan_leg(
            (self.x, self.y), order.restaurant.as_point())

    def _complete_leg(self, now):
        """Handle arrival at the end of the current leg.

        Arriving at the restaurant starts the delivery leg. Arriving at the
        customer completes the order, releases it from the rider and returns
        the rider to idle.

        Args:
            now: Current tick.
        """
        order = self.current_order
        if self.state == STATE_PICKING_UP:
            self._record("arrived_at_merchant", order.id)
            order.set_status(STATUS_DELIVERING)
            self.state = STATE_DELIVERING
            self.path, self.special_case = _planner.plan_leg(
                (self.x, self.y), order.customer.as_point())
        elif self.state == STATE_DELIVERING:
            self._record("delivered_to_customer", order.id)
            order.complete(now)
            if order in self.orders:
                self.orders.remove(order)
            self.state = STATE_IDLE
            self.current_order = None
            self.path = []
            self.special_case = False
            logger.info("Order %d completed by rider %d at tick %d",
                        order.id, self.rider_id, now)

    def _advance(self, budget):
        """Move along the current path using at most ``budget`` units.

        Movement is axis-aligned: the rider moves along x toward the next
        waypoint when x differs, otherwise along y. Reached waypoints are
        removed from the path.

        Args:
            budget: Maximum distance allowed this tick.

        Returns:
            Distance actually moved.
        """
        moved = 0
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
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
            moved += step
            if (self.x, self.y) == (tx, ty):
                self.path.pop(0)
        if moved:
            self.total_distance += moved
            if self.current_order is not None:
                self.current_order.add_distance(moved)
        return moved

    def move(self):
        """Advance the rider by one tick.

        An idle rider with a waiting order accepts it on this tick (logging
        ``accepted_order``); acceptance itself consumes the tick. Riders with
        an active order move up to ``speed`` units on each tick, handling
        arrivals and state transitions along the way.
        """
        now = self._now()
        if self.state == STATE_IDLE:
            order = self._next_assigned_order()
            if order is None:
                return
            self._accept_order(order, now)
            return

        budget = self.speed
        while budget > 0 and self.current_order is not None:
            if not self.path:
                self._complete_leg(now)
                continue
            budget -= self._advance(budget)

    def recover(self):
        """Reset the rider to a consistent idle state after an error.

        The interrupted order (if any) is returned to the assigned status so
        it can be executed again.
        """
        if (self.current_order is not None
                and self.current_order.status != STATUS_COMPLETED):
            self.current_order.set_status(STATUS_ASSIGNED)
        self.current_order = None
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False
        self._record("recovered", None)

    def to_dict(self):
        """Return a JSON-serialisable dictionary describing the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "total_distance": self.total_distance,
            "log": list(self.log),
        }

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={self.state_name})")
