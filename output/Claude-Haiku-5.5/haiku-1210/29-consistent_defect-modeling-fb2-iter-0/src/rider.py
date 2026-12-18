"""Rider entity: state machine, street-based movement and event logging."""

import logging
from collections import deque

from constants import RIDER_SPEED, RIDER_START_X, RIDER_START_Y
from globalvar import get_value
from order_model import Order
from path_planner import PathPlanner

LOGGER = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "Idle",
    STATE_PICKING_UP: "Picking up",
    STATE_DELIVERING: "Delivering",
}

_PICKUP = "pickup"
_DROPOFF = "dropoff"


def _sign(value):
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class _OrderList(list):
    """List of a rider's orders that notifies the rider on assignment.

    Appending an order is the assignment action. The owning rider accepts
    the order immediately, which performs the Idle -> Picking Up transition.
    """

    def __init__(self, owner):
        """Create an empty order list bound to ``owner``."""
        super().__init__()
        self._owner = owner

    def append(self, order):
        """Append ``order`` and notify the owning rider."""
        super().append(order)
        self._owner._on_order_assigned(order)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Orders are assigned by appending them to ``orders``. Appending accepts
    the order (Idle -> Picking Up). ``move()`` also accepts any order that
    has not yet been accepted, then plans the route through the restaurant
    and customer, and advances the rider.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current map coordinates.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: All orders ever assigned, including completed history.
        special_case: True during zero-length or straight-line legs.
        log: List of event dicts with exactly the keys "event" and "order_id".
        details: List of richer event dicts (time, position, state) used
            by the status reports.
    """

    def __init__(self, rider_id):
        """Create an idle rider at the default start location.

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id = rider_id
        self.x = RIDER_START_X
        self.y = RIDER_START_Y
        self.speed = RIDER_SPEED
        self.state = STATE_IDLE
        self.orders = _OrderList(self)
        self.special_case = False
        self.log = []
        self.details = []
        self._planner = PathPlanner()
        self._queue = deque()
        self._current = None
        self._path = []
        self._accepted_ids = set()
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    @property
    def location(self):
        """Current position as an (x, y) tuple."""
        return (self.x, self.y)

    @property
    def position(self):
        """Alias of ``location``."""
        return (self.x, self.y)

    def active_order_count(self):
        """Return the number of orders that are not yet completed."""
        return sum(1 for o in self.orders if o.status != Order.STATUS_COMPLETED)

    def has_active_orders(self):
        """Return True if the rider has at least one active order."""
        return self.active_order_count() > 0

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _now():
        """Return the global simulated tick."""
        tick = get_value("current_tick", 0)
        return tick if tick is not None else 0

    def _record(self, event, order_id):
        """Append an event to ``log`` (minimal) and ``details`` (full)."""
        self.log.append({"event": event, "order_id": order_id})
        self.details.append({
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        LOGGER.debug("Rider %s event %s order %s", self.rider_id, event, order_id)

    def _on_order_assigned(self, order):
        """Accept an order at the moment it is assigned to this rider."""
        self._accept_order(order)

    def _accept_order(self, order):
        """Accept one order if it has not been accepted before."""
        if order.id in self._accepted_ids or order.status == Order.STATUS_COMPLETED:
            return
        self._accepted_ids.add(order.id)
        if order.rider_id is None:
            order.rider_id = self.rider_id
        order.status = Order.STATUS_PICKING_UP
        self._queue.append((_PICKUP, order))
        self._queue.append((_DROPOFF, order))
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
        self._record("accepted_order", order.id)

    def _accept_new_orders(self):
        """Accept any order in ``orders`` that has not been accepted yet."""
        for order in list(self.orders):
            self._accept_order(order)

    def _start_next_leg(self):
        """Pop the next stop from the queue and plan a path to it."""
        kind, order = self._queue.popleft()
        self._current = (kind, order)
        if kind == _PICKUP:
            target = order.restaurant_pos
            self.state = STATE_PICKING_UP
        else:
            target = order.customer_pos
            self.state = STATE_DELIVERING
        self._path = self._planner.plan((self.x, self.y), target)
        straight = self.x == target[0] or self.y == target[1]
        self.special_case = (not self._path) or straight

    def _advance(self):
        """Move along the current path by up to ``speed`` units."""
        budget = self.speed
        while budget > 0 and self._path:
            tx, ty = self._path[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = tx, ty
                self._path.pop(0)
                budget -= dist
            else:
                if dx:
                    step = _sign(dx) * min(abs(dx), budget)
                    self.x += step
                    budget -= abs(step)
                if budget > 0 and dy:
                    step = _sign(dy) * min(abs(dy), budget)
                    self.y += step
                    budget -= abs(step)
                budget = 0

    def _arrive(self):
        """Handle arrival at the current stop and advance the state machine."""
        kind, order = self._current
        self._current = None
        if kind == _PICKUP:
            order.status = Order.STATUS_DELIVERING
            self.state = STATE_DELIVERING
            self._record("arrived_at_merchant", order.id)
        else:
            order.complete(self._now())
            self._record("delivered_to_customer", order.id)
            self.state = STATE_PICKING_UP if self._queue else STATE_IDLE

    # ------------------------------------------------------------------
    # Public behaviour
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick.

        Steps performed:
          1. Accept any order not yet accepted (state idle -> picking up).
          2. Start the next leg if no leg is in progress.
          3. Move along the path by ``speed`` units.
          4. On reaching a stop, switch state and log the event.
        """
        self._accept_new_orders()
        if self._current is None and self._queue:
            self._start_next_leg()
        if self._current is None:
            return
        if self._path:
            self._advance()
        if not self._path:
            self._arrive()
