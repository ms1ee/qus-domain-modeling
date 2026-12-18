"""Rider model: state machine, movement and order-event logging.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (en route to the restaurant)
    2 - delivering (en route to the customer)

Each call to ``move()`` represents one tick. Events are logged with the
names ``"spawn"``, ``"accepted_order"``, ``"arrived_at_merchant"`` and
``"delivered_to_customer"``.
"""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up",
               DELIVERING: "delivering"}

INITIAL_X = 400
INITIAL_Y = 400
INITIAL_SPEED = 10


class Point(tuple):
    """An ``(x, y)`` tuple that also exposes ``.x`` and ``.y`` attributes."""

    __slots__ = ()

    def __new__(cls, x, y):
        """Create a point from two integers."""
        return tuple.__new__(cls, (int(x), int(y)))

    @property
    def x(self):
        """Horizontal coordinate."""
        return self[0]

    @property
    def y(self):
        """Vertical coordinate."""
        return self[1]


class Rider:
    """A delivery rider that moves along roads and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate (initially 400).
        y: Current y coordinate (initially 400).
        speed: Movement speed in units per tick (initially 10).
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: All orders ever assigned, including completed ones.
        special_case: True while directly above or below the target.
        log: List of event dictionaries with keys ``"event"``,
            ``"order_id"``, ``"tick"``, ``"x"``, ``"y"`` and ``"state"``.
    """

    def __init__(self, rider_id):
        """Create an idle rider at (400, 400) with speed 10.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = rider_id
        self.x = INITIAL_X
        self.y = INITIAL_Y
        self.speed = INITIAL_SPEED
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    @property
    def position(self):
        """Current position as a ``Point`` (tuple with .x and .y)."""
        return Point(self.x, self.y)

    @property
    def location(self):
        """Current position as a ``Point`` (alias of position)."""
        return Point(self.x, self.y)

    @property
    def pos(self):
        """Current position as a ``Point`` (alias of position)."""
        return Point(self.x, self.y)

    @property
    def coordinates(self):
        """Current position as a ``Point`` (alias of position)."""
        return Point(self.x, self.y)

    @property
    def current_position(self):
        """Current position as a ``Point`` (alias of position)."""
        return Point(self.x, self.y)

    def get_position(self):
        """Return the current position as a ``Point``."""
        return Point(self.x, self.y)

    def get_location(self):
        """Return the current position as a ``Point``."""
        return Point(self.x, self.y)

    def _tick(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick") or 0

    def _record(self, event, order_id):
        """Append an event to the rider log.

        Args:
            event: Event name.
            order_id: Related order ID, or ``None``.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self._tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("rider %s %s order=%s at (%s,%s)",
                    self.rider_id, event, order_id, self.x, self.y)

    def pending_orders(self):
        """Return the orders that are not yet completed, in FIFO order."""
        return [order for order in self.orders if order.is_pending()]

    def has_pending_orders(self):
        """Return True if the rider has at least one uncompleted order."""
        return any(order.is_pending() for order in self.orders)

    def current_order(self):
        """Return the order currently being served, or ``None``."""
        pending = self.pending_orders()
        return pending[0] if pending else None

    def current_target(self):
        """Return the coordinates the rider is heading to, or ``None``.

        Picking up heads to the restaurant; delivering heads to the customer.
        """
        order = self.current_order()
        if order is None:
            return None
        if self.state == PICKING_UP:
            return order.res_pos
        if self.state == DELIVERING:
            return order.cus_pos
        return None

    def _log_new_acceptances(self):
        """Log an 'accepted_order' event for each newly seen pending order."""
        for order in self.pending_orders():
            if not order.accepted_logged:
                order.accepted_logged = True
                self._record("accepted_order", order.id)

    def _handle_arrival(self, tick_now):
        """Apply the state transition for arriving at the current target."""
        order = self.current_order()
        if self.state == PICKING_UP:
            order.mark_picked_up()
            self.state = DELIVERING
            self._record("arrived_at_merchant", order.id)
        elif self.state == DELIVERING:
            order.complete(tick_now)
            self._record("delivered_to_customer", order.id)
            self.state = PICKING_UP if self.has_pending_orders() else IDLE
            self.special_case = False

    def move(self):
        """Advance the rider by one tick.

        State transitions:
            * idle -> picking up when an order is assigned ("accepted_order")
            * picking up -> delivering on arrival at the restaurant
              ("arrived_at_merchant")
            * delivering -> picking up (next order) or idle when the order is
              delivered ("delivered_to_customer")

        Acceptance and the first movement step happen in the same tick.
        """
        tick_now = self._tick()
        self._log_new_acceptances()

        if self.state == IDLE:
            if not self.has_pending_orders():
                return
            self.state = PICKING_UP

        target = self.current_target()
        if target is None:
            self.state = IDLE
            return

        if (self.x, self.y) == target:
            self._handle_arrival(tick_now)
            return

        self.x, self.y, self.special_case = self._planner.next_position(
            self.x, self.y, target[0], target[1], self.speed)

        if (self.x, self.y) == target:
            self._handle_arrival(tick_now)

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
        }
