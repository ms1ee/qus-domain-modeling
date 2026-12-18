"""Rider model: state machine, street movement and event logging."""

import logging

import config
import globalvar
from order_model import ORDER_ASSIGNED, ORDER_DELIVERING, ORDER_PENDING, ORDER_PICKING_UP
from path_planner import PathPlanner

LOGGER = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Orders appended to rider.orders are assignable even before assign_to() ran.
ASSIGNABLE_ORDER_STATUSES = (ORDER_PENDING, ORDER_ASSIGNED)
ACTIVE_ORDER_STATUSES = (ORDER_PENDING, ORDER_ASSIGNED, ORDER_PICKING_UP, ORDER_DELIVERING)
IN_PROGRESS_STATUSES = (ORDER_PICKING_UP, ORDER_DELIVERING)


def _current_tick():
    """Return the current simulation tick."""
    return int(globalvar.get_value("current_tick", 0) or 0)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Orders are assigned by appending them to ``rider.orders``. The state
    transitions and log entries happen inside :meth:`move`:

    * Idle (0) -> Picking Up (1) when an assigned order is accepted
      (event ``accepted_order``; accepting consumes the tick).
    * Picking Up (1) -> Delivering (2) on reaching the restaurant
      (event ``arrived_at_merchant``).
    * Delivering (2) -> Picking Up (1) or Idle (0) after delivery
      (event ``delivered_to_customer``).

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering (alias: ``status``).
        orders: Assigned orders, including completed delivery history.
        special_case: True while aligned with the current target.
        log: List of dict entries with keys "event" and "order_id".
        details: Parallel list of detailed dict entries (time, location,
            rider state) used by the ``riders`` command.
        distance_travelled: Total street distance moved so far.
    """

    def __init__(self, rider_id):
        """Create a rider at the default start location.

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id = int(rider_id)
        self.x = config.RIDER_START_X
        self.y = config.RIDER_START_Y
        self.speed = config.RIDER_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.details = []
        self.distance_travelled = 0
        self.planner = PathPlanner()
        self._record("spawn", None)

    @property
    def status(self):
        """Current status enum value (0 idle, 1 picking up, 2 delivering)."""
        return self.state

    @status.setter
    def status(self, value):
        self.state = int(value)

    @property
    def location(self):
        """Current position as a list ``[x, y]``."""
        return [self.x, self.y]

    @property
    def position(self):
        """Current position as a list ``[x, y]`` (alias of ``location``)."""
        return [self.x, self.y]

    def _pos(self):
        """Return the current position as a tuple for internal comparisons."""
        return (self.x, self.y)

    def state_name(self):
        """Return a human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self):
        """Return orders that have not been delivered yet."""
        return [o for o in self.orders if o.status in ACTIVE_ORDER_STATUSES]

    def current_order(self):
        """Return the order currently being picked up or delivered, if any."""
        for order in self.orders:
            if order.status in IN_PROGRESS_STATUSES:
                return order
        return None

    def move(self):
        """Advance the rider by one tick, applying state transitions.

        Idle riders accept the next assigned order and spend this tick doing
        so. Otherwise the rider moves up to ``speed`` units along streets
        toward the restaurant (picking up) or the customer (delivering), and
        transitions are applied when the target point is reached.
        """
        tick = _current_tick()
        if self.state == STATE_IDLE:
            self._accept_next_order(tick)
            self.special_case = False
            return

        order = self.current_order()
        if order is None:
            self.state = STATE_IDLE
            self.special_case = False
            return

        if self.state == STATE_PICKING_UP:
            target = order.restaurant_pos
            if self._pos() != target:
                self._travel_to(*target)
            if self._pos() == target:
                self.state = STATE_DELIVERING
                order.status = ORDER_DELIVERING
                self.special_case = False
                self._record("arrived_at_merchant", order.id, tick)
        elif self.state == STATE_DELIVERING:
            target = order.customer_pos
            if self._pos() != target:
                self._travel_to(*target)
            if self._pos() == target:
                order.complete(tick)
                self._record("delivered_to_customer", order.id, tick)
                self.state = STATE_IDLE
                self.special_case = False
                self._accept_next_order(tick)

    def _accept_next_order(self, tick):
        """Accept the next assignable order, if any.

        Returns:
            bool: True when an order was accepted and the rider is picking up.
        """
        for order in self.orders:
            if order.status in ASSIGNABLE_ORDER_STATUSES:
                order.status = ORDER_PICKING_UP
                self.state = STATE_PICKING_UP
                self._record("accepted_order", order.id, tick)
                return True
        self.state = STATE_IDLE
        return False

    def _travel_to(self, tx, ty):
        """Move one tick toward ``(tx, ty)`` along the street grid."""
        nx, ny = self.planner.next_position(self.x, self.y, tx, ty, self.speed)
        self.distance_travelled += abs(nx - self.x) + abs(ny - self.y)
        self.x, self.y = nx, ny
        aligned = self.x == tx or self.y == ty
        self.special_case = aligned and (self.x, self.y) != (tx, ty)

    def _record(self, event, order_id, tick=None):
        """Record an event in ``log`` (interface keys) and ``details``."""
        entry_tick = _current_tick() if tick is None else tick
        self.log.append({"event": event, "order_id": order_id})
        self.details.append({
            "event": event,
            "order_id": order_id,
            "tick": entry_tick,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        LOGGER.debug("Rider %s: %s (order %s)", self.rider_id, event, order_id)

    def __repr__(self):
        return (
            f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
            f"state={self.state_name()})"
        )
