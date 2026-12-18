"""Rider model: status machine, movement along streets and event logging.

Rider states:
    0 -- idle (available for new orders)
    1 -- picking up (en route to the restaurant)
    2 -- delivering (en route to the customer)

Each call to ``move()`` advances the rider by exactly one tick. A tick either
accepts a waiting order (idle -> picking up), or moves the rider up to
``speed`` units toward its current destination and, if the destination is
reached, performs the state transition (picking up -> delivering, or
delivering -> completed followed by picking up the next queued order or idle).
Events are recorded in ``rider.log`` as dictionaries with at least the keys
"event" and "order_id".

An order is assigned to a rider by appending it to ``rider.orders``; the rider
starts serving any non-completed order in that list that has not yet started.
"""

import logging

from config import CONFIG
from globalvar import get_value
from order_model import STATUS_ASSIGNED, STATUS_COMPLETED, STATUS_PENDING
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


def _now():
    """Return the current simulated tick."""
    return get_value("time") or 0


class Rider:
    """A delivery rider who moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique integer identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: Current status (0 idle, 1 picking up, 2 delivering).
        orders: All orders ever assigned to this rider (history included).
        special_case: True when the rider is directly above or below its target.
        current_order: The order currently being served, or None.
        log: List of event dictionaries recording status changes.
    """

    def __init__(self, rider_id):
        """Create an idle rider at the default start position.

        Args:
            rider_id: Unique integer identifier for the rider.
        """
        self.rider_id = rider_id
        self.x = CONFIG["rider_start_x"]
        self.y = CONFIG["rider_start_y"]
        self.speed = CONFIG["rider_speed"]
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.current_order = None
        self.log = []
        self._record(EVENT_SPAWN, None)

    def position(self):
        """Return the current position as an (x, y) tuple."""
        return (self.x, self.y)

    def state_name(self):
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self):
        """Return orders assigned to this rider that are not yet completed."""
        return [order for order in self.orders if order.status != STATUS_COMPLETED]

    def next_assigned_order(self):
        """Return the waiting order whose restaurant is nearest to the rider.

        A waiting order is one in this rider's list that has not been started
        yet (status "pending" or "assigned"). This is the multi-destination
        optimisation: when several orders are queued, the closest restaurant
        is served first.

        Returns:
            The chosen Order, or None if no order is waiting to be started.
        """
        candidates = [order for order in self.orders
                      if order.status in (STATUS_PENDING, STATUS_ASSIGNED)]
        if not candidates:
            return None
        return min(candidates,
                   key=lambda order: PathPlanner.manhattan(self.position(), order.res_pos))

    def move(self):
        """Advance the rider by one tick.

        Behaviour for one tick:
            * Idle with a waiting order: accept it (state becomes picking up).
              No movement happens in the accepting tick.
            * Otherwise: move up to ``speed`` units toward the destination.
              If the destination is then reached, the state transition happens
              (arrival at restaurant, or delivery to customer).
        """
        now = _now()
        if self.state == STATE_IDLE:
            next_order = self.next_assigned_order()
            if next_order is not None:
                self._accept(next_order, now)
            return

        target = self._target()
        if target is None:
            logger.warning("Rider %d had an inconsistent state; resetting to idle.",
                           self.rider_id)
            self.state = STATE_IDLE
            self.current_order = None
            return

        if self.position() != target:
            new_x, new_y, used = PathPlanner.advance(self.x, self.y,
                                                     target[0], target[1], self.speed)
            if used > 0:
                self.x, self.y = new_x, new_y
            self.special_case = self.x == target[0] or self.y == target[1]

        if self.position() == target:
            if self.state == STATE_PICKING_UP:
                self._arrive_merchant(now)
            else:
                self._deliver(now)

    def _target(self):
        """Return the current destination for the rider's state, or None."""
        if self.current_order is None:
            return None
        if self.state == STATE_PICKING_UP:
            return self.current_order.res_pos
        if self.state == STATE_DELIVERING:
            return self.current_order.cus_pos
        return None

    def _accept(self, order, now):
        """Start serving an order: move to the picking-up state."""
        if order not in self.orders:
            self.orders.append(order)
        if order.rider_id is None:
            order.rider_id = self.rider_id
        if order.assigned_time is None:
            order.assigned_time = now
        self.current_order = order
        self.state = STATE_PICKING_UP
        order.start_pickup(now)
        self._record(EVENT_ACCEPTED, order.id)

    def _arrive_merchant(self, now):
        """Record arrival at the restaurant and switch to delivering."""
        self.state = STATE_DELIVERING
        self.current_order.arrive_pickup(now)
        self._record(EVENT_ARRIVED_MERCHANT, self.current_order.id)

    def _deliver(self, now):
        """Complete the current order and pick up the next queued order if any."""
        order = self.current_order
        order.complete(now)
        self.current_order = None
        self._record(EVENT_DELIVERED, order.id)
        next_order = self.next_assigned_order()
        if next_order is not None:
            self._accept(next_order, now)
        else:
            self.state = STATE_IDLE

    def _record(self, event, order_id):
        """Append an event entry to the rider's log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID, or None.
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
        logger.debug("Rider %d event=%s order=%s", self.rider_id, event, order_id)
