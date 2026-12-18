"""Rider model: movement, state transitions and delivery logging.

Rider states:
    0 (Idle): available for new orders.
    1 (Picking Up): en route to the restaurant.
    2 (Delivering): en route to the customer.
"""

import logging

from globalvar import get_value
from path_planner import PathPlanner

LOGGER = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "Idle",
    STATE_PICKING_UP: "Picking Up",
    STATE_DELIVERING: "Delivering",
}

START_X = 400
START_Y = 400
# Initial rider attributes (System Initialization section): speed 10 units/tick.
DEFAULT_SPEED = 10

_PLANNER = PathPlanner()

# Statuses of orders that have been handed to a rider but not yet started.
_QUEUED_STATUSES = ("pending", "assigned")


def _current_tick():
    """Return the current simulated tick (0 if unavailable)."""
    return get_value("current_tick", 0) or 0


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement speed in units per tick.
        state: Current status enum (0, 1 or 2).
        orders: All orders assigned to this rider (history included).
        special_case: True when the current leg is a straight-line move.
        route: Remaining waypoints of the current leg.
        current_order: Order currently being processed, or None.
        log: List of dict entries describing key status changes.
    """

    def __init__(self, rider_id):
        """Create an idle rider at the default start location.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = int(rider_id)
        self.x = START_X
        self.y = START_Y
        self.speed = DEFAULT_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.current_order = None
        self.log = []
        self._record("spawn", None)
        LOGGER.info("Rider %d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    @property
    def position(self):
        """Return the current position as a tuple ``(x, y)``."""
        return self.x, self.y

    def active_order_count(self):
        """Return the number of assigned orders that are not completed."""
        return sum(1 for order in self.orders if order.status != "completed")

    def is_idle(self):
        """Return True if the rider has no work and is available."""
        return (self.state == STATE_IDLE
                and self.current_order is None
                and self.active_order_count() == 0)

    def move(self):
        """Advance the rider by one tick.

        Handles accepting queued orders, moving along the route, and the
        state transitions Idle -> Picking Up -> Delivering -> (Picking Up|Idle).
        """
        if self.current_order is None:
            queued = self._next_queued_order()
            if queued is None:
                self.state = STATE_IDLE
                return
            self._accept(queued)

        if self.state == STATE_PICKING_UP:
            if self._advance(self.speed):
                self._arrive_at_merchant()
        elif self.state == STATE_DELIVERING:
            if self._advance(self.speed):
                self._deliver()

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.to_dict() for order in self.orders],
        }

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        LOGGER.debug("Rider %d event %s order %s", self.rider_id, event, order_id)

    def _next_queued_order(self):
        """Return the first order handed to this rider but not yet started."""
        for order in self.orders:
            if order.status in _QUEUED_STATUSES:
                return order
        return None

    def _accept(self, order):
        """Start processing an order: Idle/Delivering -> Picking Up."""
        self.current_order = order
        order.status = "picking_up"
        self.state = STATE_PICKING_UP
        self.route = _PLANNER.plan(self.position, order.restaurant_pos)
        self.special_case = PathPlanner.is_straight(self.position, order.restaurant_pos)
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self):
        """Handle arrival at the restaurant: Picking Up -> Delivering."""
        order = self.current_order
        self.state = STATE_DELIVERING
        order.status = "delivering"
        self.route = _PLANNER.plan(self.position, order.customer_pos)
        self.special_case = PathPlanner.is_straight(self.position, order.customer_pos)
        self._record("arrived_at_merchant", order.id)

    def _deliver(self):
        """Handle delivery completion and transition to the next state."""
        order = self.current_order
        order.complete(_current_tick())
        self._record("delivered_to_customer", order.id)
        self.current_order = None
        self.route = []
        self.special_case = False
        nxt = self._next_queued_order()
        if nxt is not None:
            self._accept(nxt)
        else:
            self.state = STATE_IDLE

    def _advance(self, budget):
        """Move along the route using at most ``budget`` units.

        Args:
            budget: Maximum distance (Manhattan units) to travel.

        Returns:
            True if the route has been fully consumed (arrived).
        """
        while self.route and budget > 0:
            tx, ty = self.route[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = tx, ty
                budget -= dist
                self.route.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
        return not self.route
