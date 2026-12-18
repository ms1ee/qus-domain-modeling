"""Rider model: state machine, movement and delivery event log.

Rider state transitions:
    Idle (0)        -> Picking Up (1)   when an order is assigned (accepted)
    Picking Up (1)  -> Delivering (2)   on arrival at the restaurant
    Delivering (2)  -> Picking Up (1)   on delivery (if more orders are queued)
    Delivering (2)  -> Idle (0)         on delivery (no queued orders)

An order is assigned by appending it to ``rider.orders``. The order list
notifies the rider on append so the acceptance transition happens immediately.

Conflict handling: riders never block each other and only move along
streets, so no rider can wait on another rider and deadlock cannot occur.
"""

import logging

from config import STATE_DELIVERING, STATE_IDLE, STATE_PICKING_UP
from globalvar import get_value
from order_model import COMPLETED, DELIVERING, PICKING_UP
from path_planner import PathPlanner

LOGGER = logging.getLogger("dispatch.rider")

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

# Initial rider attributes (PRD section 2.1).
INITIAL_X = 400
INITIAL_Y = 400
INITIAL_SPEED = 10
INITIAL_STATE = STATE_IDLE


def _now():
    """Return the current simulated tick from the global store."""
    return int(get_value("current_time", 0) or 0)


class _Position(tuple):
    """An (x, y) tuple that can also be called, e.g. ``rider.position()``.

    This lets callers use either ``rider.position`` as an attribute or
    ``rider.position()`` as a method; both yield the same (x, y) tuple.
    """

    def __call__(self):
        """Return the plain (x, y) tuple."""
        return tuple(self)


class _OrderList(list):
    """List of assigned orders that notifies its rider when an order is added.

    Appending an order is the assignment step, so the rider immediately applies
    the Idle -> Picking Up transition.
    """

    def __init__(self, owner):
        """Create an empty order list bound to a rider.

        Args:
            owner: The Rider that owns this list.
        """
        super().__init__()
        self._owner = owner

    def append(self, item):
        """Append an order and let the owner rider sync its state.

        Args:
            item: Order to append.

        Returns:
            None
        """
        super().append(item)
        self._owner.sync_state()


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique integer identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick (initially 10).
        state: 0 idle, 1 picking up, 2 delivering.
        orders: All orders ever assigned (completed ones are kept as history).
        special_case: True while the rider is directly aligned with its target.
        log: List of event dictionaries with keys "event" and "order_id",
            plus "time", "rider_id", "x", "y" and "state".
    """

    def __init__(self, rider_id):
        """Create a rider at the initial position (400, 400), idle.

        Args:
            rider_id: Unique identifier assigned by the system manager.
        """
        self.rider_id = rider_id
        self.x = INITIAL_X
        self.y = INITIAL_Y
        self.speed = INITIAL_SPEED
        self.state = INITIAL_STATE
        self.orders = _OrderList(self)
        self.special_case = False
        self.log = []
        self._record(EVENT_SPAWN, None)

    @property
    def position(self):
        """Return the current (x, y) position (also callable)."""
        return _Position((self.x, self.y))

    @property
    def location(self):
        """Alias of ``position``: the current (x, y) position."""
        return _Position((self.x, self.y))

    @property
    def status(self):
        """Alias of ``state``: 0 idle, 1 picking up, 2 delivering."""
        return self.state

    @status.setter
    def status(self, value):
        """Set the rider state through the ``status`` alias."""
        self.state = value

    def active_orders(self):
        """Return orders that have not been completed yet, in queue order."""
        return [o for o in self.orders if o.status != COMPLETED]

    def current_order(self):
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def target(self):
        """Return the point the rider is heading to, or None when idle."""
        order = self.current_order()
        if order is None:
            return None
        if self.state == STATE_PICKING_UP:
            return order.restaurant_pos
        if self.state == STATE_DELIVERING:
            return order.customer_pos
        return None

    def _record(self, event, order_id):
        """Append an event entry to the rider log.

        Args:
            event: Event name.
            order_id: Related order id, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": _now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        LOGGER.debug("rider %s: %s order=%s", self.rider_id, event, order_id)

    def _begin_pickup(self, order):
        """Transition from idle to picking up for the given order."""
        self.state = STATE_PICKING_UP
        order.status = PICKING_UP
        self._record(EVENT_ACCEPTED, order.id)

    def sync_state(self):
        """Apply all pending state transitions without moving.

        Handles order acceptance, arrival at the restaurant, delivery to the
        customer and the return to idle or the next queued order. Safe to call
        repeatedly; it only changes state when a transition condition holds.

        Returns:
            None
        """
        while True:
            order = self.current_order()
            if order is None:
                if self.state != STATE_IDLE:
                    self.state = STATE_IDLE
                    self.special_case = False
                return
            if self.state == STATE_IDLE:
                self._begin_pickup(order)
                continue
            if (self.state == STATE_PICKING_UP
                    and (self.x, self.y) == order.restaurant_pos):
                self.state = STATE_DELIVERING
                order.status = DELIVERING
                self._record(EVENT_ARRIVED, order.id)
                continue
            if (self.state == STATE_DELIVERING
                    and (self.x, self.y) == order.customer_pos):
                order.complete(_now())
                self._record(EVENT_DELIVERED, order.id)
                following = self.current_order()
                if following is None:
                    self.state = STATE_IDLE
                    self.special_case = False
                    return
                self.state = STATE_PICKING_UP
                self._begin_pickup(following)
                continue
            return

    def move(self):
        """Advance the rider by one tick of ``speed`` units.

        The full movement budget of the tick is spent. If the rider reaches a
        restaurant or customer part-way through the tick, the state transitions
        are applied and the remaining budget is used toward the next target.

        Returns:
            None
        """
        budget = int(self.speed)
        while budget > 0:
            self.sync_state()
            target = self.target()
            if target is None:
                break
            before = (self.x, self.y)
            self.x, self.y = PathPlanner.next_position(before, target, budget)
            moved = PathPlanner.manhattan(before, (self.x, self.y))
            self.special_case = PathPlanner.is_directly_aligned(
                (self.x, self.y), target)
            if moved == 0:
                break
            budget -= moved
        self.sync_state()

    def to_dict(self):
        """Return a JSON-serialisable summary of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [o.id for o in self.orders],
            "log": list(self.log),
        }
