"""Rider model: state machine, street-based movement and event log.

Rider state transitions::

    IDLE (0) --new order--> PICKING_UP (1) --arrive at restaurant-->
    DELIVERING (2) --deliver to customer--> PICKING_UP (1) if another order
    is queued, otherwise IDLE (0).

Every transition and the spawn event are appended to :attr:`Rider.log`.
An order is assigned to a rider by appending it to ``rider.orders``.
"""

import logging
from typing import NamedTuple

from globalvar import get_value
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

DEFAULT_SPEED = 10
SPAWN_X = 400
SPAWN_Y = 400

_PLANNER = PathPlanner()


class Location(NamedTuple):
    """A map location with ``x`` and ``y`` attributes.

    Behaves like an ``(x, y)`` tuple, so it compares equal to plain tuples.
    """

    x: int
    y: int


def _current_tick():
    """Return the current global simulation tick."""
    return get_value("current_tick", 0)


def _sign(value):
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class Rider:
    """A delivery rider who moves on the street grid.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current integer coordinates.
        speed: Movement speed in units per tick.
        state: Integer state enum (0 idle, 1 picking up, 2 delivering).
        orders: All orders ever assigned to this rider (completed orders
            remain as delivery history).
        special_case: True while the rider travels in a straight line
            (directly above/below or beside its target).
        current_order: Order currently being served, or ``None``.
        target: Current destination ``(x, y)``, or ``None``.
        route: Remaining waypoints to the target.
        log: List of event dictionaries with keys ``tick``, ``event``,
            ``order_id``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id, x=SPAWN_X, y=SPAWN_Y, speed=DEFAULT_SPEED):
        """Create a rider and record a ``spawn`` event.

        Args:
            rider_id: Unique integer identifier.
            x: Initial x coordinate (default 400).
            y: Initial y coordinate (default 400).
            speed: Movement speed in units per tick (default 10).
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.current_order = None
        self.target = None
        self.route = []
        self.log = []
        self._log("spawn")

    # ------------------------------------------------------------------
    # Position accessors (readable and settable)
    # ------------------------------------------------------------------
    @staticmethod
    def _coerce_point(value):
        """Convert a tuple, list, Location or object with x/y to ``(x, y)``."""
        if hasattr(value, "x") and hasattr(value, "y"):
            return int(value.x), int(value.y)
        x, y = value
        return int(x), int(y)

    def _get_location(self):
        """Return the current position as a :class:`Location`."""
        return Location(self.x, self.y)

    def _set_location(self, value):
        """Set the current position from a tuple, list or Location."""
        self.x, self.y = self._coerce_point(value)

    location = property(_get_location, _set_location,
                        doc="Current position as a Location (settable).")
    position = property(_get_location, _set_location,
                        doc="Current position as a Location (settable).")
    pos = property(_get_location, _set_location,
                   doc="Current position as a Location (settable).")

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def active_orders(self):
        """Return orders assigned to this rider that are not yet completed."""
        return [order for order in self.orders if order.status != "completed"]

    def is_idle(self):
        """Return True if the rider is available for a new order."""
        return self.state == STATE_IDLE and not self.active_orders()

    def distance_to(self, point):
        """Return the Euclidean distance from the rider to ``point``."""
        dx = self.x - point[0]
        dy = self.y - point[1]
        return (dx * dx + dy * dy) ** 0.5

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "log": list(self.log),
        }

    # ------------------------------------------------------------------
    # Event log
    # ------------------------------------------------------------------
    def _log(self, event, order_id=None):
        """Append an event entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order identifier, if any.
        """
        entry = {
            "tick": _current_tick(),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %s: %s (order %s)", self.rider_id, event, order_id)

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _set_target(self, point):
        """Set a new destination and plan the street route to it."""
        self.target = (int(point[0]), int(point[1]))
        self._replan()

    def _replan(self):
        """Re-plan the route from the rider's current position to the target.

        Re-planning every tick keeps the route consistent even if the
        position was changed outside of :meth:`move`.
        """
        if self.target is None:
            self.route = []
            self.special_case = False
            return
        self.route = _PLANNER.plan((self.x, self.y), self.target)
        self.special_case = self.x == self.target[0] or self.y == self.target[1]

    def _advance(self):
        """Move up to ``speed`` units along the planned route.

        Returns:
            True if the rider has reached its current target, else False.
        """
        if self.target is None:
            return False
        self._replan()
        budget = self.speed
        while budget > 0 and self.route:
            wx, wy = self.route[0]
            dx = wx - self.x
            dy = wy - self.y
            distance = abs(dx) + abs(dy)
            if distance <= budget:
                self.x, self.y = wx, wy
                self.route.pop(0)
                budget -= distance
            else:
                if dx != 0:
                    self.x += _sign(dx) * budget
                else:
                    self.y += _sign(dy) * budget
                budget = 0
        return not self.route and (self.x, self.y) == self.target

    def move(self):
        """Advance the rider by one tick.

        Handles the idle -> picking up transition when an order is waiting,
        moves along the route, and processes arrival at the restaurant or the
        customer.
        """
        if self.current_order is None:
            next_order = self._next_waiting_order()
            if next_order is None:
                return
            self._accept(next_order)
        if not self._advance():
            return
        if self.state == STATE_PICKING_UP:
            self._arrive_at_merchant()
        elif self.state == STATE_DELIVERING:
            self._deliver()

    def recover(self):
        """Restore a consistent movement state after an unexpected error.

        The route is re-planned to the destination implied by the rider's
        state, or the rider is reset to idle if it has no active order.
        """
        logger.warning("recovering rider %s", self.rider_id)
        self.route = []
        self.target = None
        if self.current_order is None:
            self.state = STATE_IDLE
            return
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
        if self.state == STATE_PICKING_UP:
            self._set_target(self.current_order.res_pos)
        else:
            self._set_target(self.current_order.cus_pos)

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _next_waiting_order(self):
        """Return the earliest assigned order not yet accepted, or ``None``.

        Orders appended to :attr:`orders` directly (status ``pending``) and
        orders assigned through :meth:`Order.assign_to` (status ``assigned``)
        are both waiting for acceptance.
        """
        for order in self.orders:
            if order.status in ("pending", "assigned"):
                return order
        return None

    def _accept(self, order):
        """Accept an order: idle -> picking up, and head to the restaurant."""
        if order.rider_id != self.rider_id:
            order.assign_to(self.rider_id)
        if order not in self.orders:
            self.orders.append(order)
        self.current_order = order
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._set_target(order.res_pos)
        self._log("accepted_order", order.id)

    def _arrive_at_merchant(self):
        """Pick up the food: picking up -> delivering, and head to customer."""
        order = self.current_order
        self.state = STATE_DELIVERING
        order.status = "delivering"
        self._set_target(order.cus_pos)
        self._log("arrived_at_merchant", order.id)

    def _deliver(self):
        """Complete the delivery and release the rider.

        The completed order stays in :attr:`orders` as history. If another
        order is waiting, the rider immediately starts picking it up.
        """
        order = self.current_order
        order.mark_completed(_current_tick())
        self._log("delivered_to_customer", order.id)
        self.current_order = None
        self.target = None
        self.route = []
        self.special_case = False
        self.state = STATE_IDLE
        next_order = self._next_waiting_order()
        if next_order is not None:
            self._accept(next_order)
