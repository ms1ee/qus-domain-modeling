"""Rider model: position, state machine, route following and event log.

Rider state machine (values from constants.STATE_*):
    IDLE (0)        --order assigned-->           PICKING_UP (1)
    PICKING_UP (1)  --arrive at restaurant-->     DELIVERING (2)
    DELIVERING (2)  --arrive at customer-->       IDLE (0), or
                                                  PICKING_UP (1) if more
                                                  orders are queued.

An order is assigned by appending it to ``rider.orders``. The orders list
notifies the rider on every append, so direct appends and
``Rider.accept_order`` behave identically.
"""

import logging

import constants as C
import globalvar
from order_model import ORDER_DELIVERING, ORDER_PICKING_UP
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_NAMES = {
    C.STATE_IDLE: "idle",
    C.STATE_PICKING_UP: "picking up",
    C.STATE_DELIVERING: "delivering",
}


def _sign(value):
    """Return -1, 0 or 1 according to the sign of value."""
    return (value > 0) - (value < 0)


def _clamped_step(delta, budget):
    """Return a signed step of at most budget units in the direction of delta."""
    return _sign(delta) * min(abs(delta), budget)


class _OrderList(list):
    """List of a rider's orders that notifies the owning rider on append."""

    def __init__(self, owner):
        super().__init__()
        self._owner = owner

    def append(self, order):
        """Append an order and let the owning rider react to it."""
        super().append(order)
        self._owner._on_order_added(order)


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current integer coordinates.
        speed: Units travelled per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; orders[0] is the order being served.
        special_case: True while the target lies directly above/below or
            beside the rider (straight-line movement).
        log: List of dict entries with keys "event", "order_id", "tick",
            "rider_id", "x", "y", "state".
    """

    _planner = PathPlanner()

    def __init__(self, rider_id, x=C.SPAWN_X, y=C.SPAWN_Y,
                 speed=C.RIDER_SPEED):
        """Create a rider, idle, at the spawn point.

        Args:
            rider_id: Unique identifier assigned by the system.
            x: Initial x coordinate.
            y: Initial y coordinate.
            speed: Units per tick.
        """
        self.rider_id = rider_id
        self.x = x
        self.y = y
        self.speed = speed
        self.state = C.STATE_IDLE
        self.orders = _OrderList(self)
        self.special_case = False
        self.route = []
        self.route_target = None
        self.wait_ticks = 0
        self.distance_travelled = 0
        self.log = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def position(self):
        """Return the current (x, y) position."""
        return (self.x, self.y)

    def current_target(self):
        """Return the (x, y) the rider is heading to, or None if idle."""
        if not self.orders:
            return None
        if self.state == C.STATE_PICKING_UP:
            return self.orders[0].restaurant
        if self.state == C.STATE_DELIVERING:
            return self.orders[0].customer
        return None

    def state_name(self):
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def describe(self):
        """Return a one-line description of the rider."""
        order_ids = [getattr(o, "id", None) for o in self.orders]
        return (f"Rider {self.rider_id} at ({self.x}, {self.y}) "
                f"[{self.state_name()}] orders={order_ids} "
                f"speed={self.speed}")

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "order_ids": [getattr(o, "id", None) for o in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
        }

    # ------------------------------------------------------------------
    # Order handling
    # ------------------------------------------------------------------
    def accept_order(self, order):
        """Accept an order by appending it to ``orders``.

        Args:
            order: Order object to append.
        """
        self.orders.append(order)

    def _on_order_added(self, order):
        """Handle a newly assigned order: transition state and log it."""
        if self.state == C.STATE_IDLE:
            self.state = C.STATE_PICKING_UP
            if hasattr(order, "status"):
                order.status = ORDER_PICKING_UP
        self._record("accepted_order", getattr(order, "id", None))

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick.

        The rider follows a street-preferring route to its current target.
        If the next waypoint is occupied by another rider it yields for up
        to MAX_WAIT_TICKS ticks, after which it proceeds (deadlock
        avoidance). Arrival triggers the state transitions and log entries.
        """
        if self.state == C.STATE_IDLE or not self.orders:
            return
        target = self.current_target()
        if target is None:
            return
        if self.route_target != target:
            self.route = self._planner.plan(self.position(), target)
            self.route_target = target
            self.special_case = (self.x == target[0] or self.y == target[1])
        if self.route:
            if (self._is_blocked(self.route[0])
                    and self.wait_ticks < C.MAX_WAIT_TICKS):
                self.wait_ticks += 1
                return
            self.wait_ticks = 0
            self._advance()
        if not self.route and self.position() == target:
            self._arrive()

    def _advance(self):
        """Move up to ``speed`` units along the remaining route."""
        remaining = self.speed
        while remaining > 0 and self.route:
            nx, ny = self.route[0]
            dx, dy = nx - self.x, ny - self.y
            distance = abs(dx) + abs(dy)
            if distance <= remaining:
                self._shift(dx, dy)
                remaining -= distance
                self.route.pop(0)
            else:
                step_x = _clamped_step(dx, remaining)
                step_y = _clamped_step(dy, remaining - abs(step_x))
                self._shift(step_x, step_y)
                remaining = 0

    def _shift(self, dx, dy):
        """Move the rider by (dx, dy) and account for the distance."""
        moved = abs(dx) + abs(dy)
        self.x += dx
        self.y += dy
        self.distance_travelled += moved
        if self.orders:
            self.orders[0].distance_travelled += moved

    def _is_blocked(self, point):
        """Return True if another rider currently occupies point."""
        for other in globalvar.get_value("riders", []) or []:
            if other is not self and other.position() == point:
                return True
        return False

    def _arrive(self):
        """Handle arrival at the current target and transition state."""
        self.route_target = None
        if not self.orders:
            self.state = C.STATE_IDLE
            return
        order = self.orders[0]
        if self.state == C.STATE_PICKING_UP:
            self.state = C.STATE_DELIVERING
            if hasattr(order, "status"):
                order.status = ORDER_DELIVERING
            self._record("arrived_at_merchant", getattr(order, "id", None))
        elif self.state == C.STATE_DELIVERING:
            self.orders.pop(0)
            if hasattr(order, "complete"):
                order.complete(globalvar.get_value("tick", 0))
            globalvar.add_value("funds", C.DELIVERY_FEE)
            if self.orders:
                # Continuous route: head straight to the next restaurant.
                self.state = C.STATE_PICKING_UP
                if hasattr(self.orders[0], "status"):
                    self.orders[0].status = ORDER_PICKING_UP
            else:
                self.state = C.STATE_IDLE
            self._record("delivered_to_customer", getattr(order, "id", None))

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": globalvar.get_value("tick", 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
