"""Rider model: state machine, movement and event logging."""

import logging

import globalvar
from order_model import STATUS_DELIVERING, STATUS_PICKING_UP
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

# Initial rider attributes (PRD 2.1): speed 10 units/tick.
# Spawn point lies on a road: x = 400 is a street line (PRD 2.4) and y = 450
# is not an integer-hundreds point, so it is not a restaurant/customer location
# (PRD 2.1 "other points represent roads").
DEFAULT_SPEED = 10
START_X = 400
START_Y = 450

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    State transitions:
        0 (idle) -> 1 (picking up) when an order is accepted.
        1 (picking up) -> 2 (delivering) on arrival at the restaurant.
        2 (delivering) -> 1 (picking up) or 0 (idle) on delivery.

    Attributes:
        rider_id: Unique rider identifier.
        x, y: Current position.
        speed: Movement speed in units per tick.
        state: Integer state (0 idle, 1 picking up, 2 delivering).
        special_case: True while moving directly above/below the target.
        orders: All assigned orders, including completed delivery history.
        log: List of event dicts with keys "event", "order_id", "time", etc.
        planner: PathPlanner used for movement.
    """

    def __init__(self, rider_id, x=START_X, y=START_Y, speed=DEFAULT_SPEED):
        """Create a rider, register it in the global rider list and log spawn.

        Args:
            rider_id: Unique identifier.
            x: Initial X coordinate (defaults to 400).
            y: Initial Y coordinate (defaults to 450, a road point).
            speed: Movement speed in units per tick (defaults to 10).
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.special_case = False
        self.orders = []
        self.log = []
        self.planner = PathPlanner()
        self._record("spawn", None)
        self._register()
        logger.info("Rider %s spawned at (%s, %s)", self.rider_id, self.x, self.y)

    def _register(self):
        """Add this rider to the global ``riders`` list if not already present."""
        riders = globalvar.get_value("riders")
        if riders is None:
            riders = []
            globalvar.set_value("riders", riders)
        if not any(existing is self for existing in riders):
            riders.append(self)

    @property
    def position(self):
        """Current position as an (x, y) tuple."""
        return (self.x, self.y)

    @property
    def location(self):
        """Alias of ``position``."""
        return (self.x, self.y)

    @property
    def pos(self):
        """Alias of ``position``."""
        return (self.x, self.y)

    @property
    def coordinates(self):
        """Alias of ``position``."""
        return (self.x, self.y)

    @property
    def status(self):
        """Alias of ``state``."""
        return self.state

    @staticmethod
    def _now():
        """Return the current simulation tick from the global store."""
        return globalvar.get_value("current_time", 0)

    def _record(self, event, order_id):
        """Append an event entry to the rider log.

        Args:
            event: Event name such as "accepted_order".
            order_id: Related order identifier, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s event %s order %s", self.rider_id, event, order_id)

    @property
    def state_name(self):
        """Human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self):
        """Return the list of orders that are not yet completed."""
        return [order for order in self.orders if order.is_active()]

    def current_order(self):
        """Return the order currently being served, or None if none is active."""
        for order in self.orders:
            if order.is_active():
                return order
        return None

    def is_idle(self):
        """Return True if the rider has no active orders."""
        return self.current_order() is None

    def assign_order(self, order):
        """Assign an order by appending it to ``orders``.

        Args:
            order: Order instance to assign.
        """
        if order in self.orders:
            return
        self.orders.append(order)
        order.assign_to(self.rider_id)
        logger.info("Order %s assigned to rider %s", order.id, self.rider_id)

    def _start_pickup(self, order):
        """Transition to picking up for the given order and log acceptance."""
        self.state = STATE_PICKING_UP
        order.set_status(STATUS_PICKING_UP)
        self._record("accepted_order", order.id)

    def move(self, advance_clock=True):
        """Advance the rider by one tick.

        Handles state transitions, movement along the planned route, arrival
        at the restaurant (logged as "arrived_at_merchant") and delivery to
        the customer (logged as "delivered_to_customer").

        Args:
            advance_clock: When True (default) this call advances the global
                simulation clock by one tick. The system passes False when it
                has already advanced the clock for the current tick.
        """
        if advance_clock:
            globalvar.set_value("current_time", self._now() + 1)
        now = self._now()

        order = self.current_order()
        if order is None:
            self.state = STATE_IDLE
            return

        if self.state == STATE_IDLE:
            self._start_pickup(order)

        target = order.restaurant_pos if self.state == STATE_PICKING_UP else order.customer_pos
        self.x, self.y, self.special_case = self.planner.step(
            self.x, self.y, target[0], target[1], self.speed
        )
        if (self.x, self.y) != tuple(target):
            return

        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.set_status(STATUS_DELIVERING)
            self._record("arrived_at_merchant", order.id)
        else:
            order.complete(now)
            self._record("delivered_to_customer", order.id)
            next_order = self.current_order()
            if next_order is None:
                self.state = STATE_IDLE
            else:
                self._start_pickup(next_order)
