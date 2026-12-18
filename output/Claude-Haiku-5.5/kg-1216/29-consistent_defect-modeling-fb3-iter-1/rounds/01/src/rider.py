"""Rider model: state machine, movement and delivery event log.

Rider state transitions:
    Idle (0)        -> Picking Up (1)   when an order is assigned (accepted)
    Picking Up (1)  -> Delivering (2)   on arrival at the restaurant
    Delivering (2)  -> Picking Up (1)   on delivery (if more orders are queued)
    Delivering (2)  -> Idle (0)         on delivery (no queued orders)

Conflict handling: riders never block each other and only move along
streets, so no rider can wait on another rider and deadlock cannot occur.
"""

import logging

from config import (DEFAULT_CONFIG, STATE_DELIVERING, STATE_IDLE,
                    STATE_PICKING_UP)
from globalvar import get_value
from order_model import COMPLETED, DELIVERING, PICKING_UP
from path_planner import PathPlanner

LOGGER = logging.getLogger("dispatch.rider")

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


def _now():
    """Return the current simulated tick from the global store."""
    return int(get_value("current_time", 0) or 0)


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
        """Create a rider at the start position on a road.

        Args:
            rider_id: Unique identifier assigned by the system manager.
        """
        self.rider_id = rider_id
        self.x = int(get_value("rider_start_x", DEFAULT_CONFIG["rider_start_x"]))
        self.y = int(get_value("rider_start_y", DEFAULT_CONFIG["rider_start_y"]))
        self.speed = int(get_value("rider_speed", DEFAULT_CONFIG["rider_speed"]))
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._record(EVENT_SPAWN, None)

    @property
    def position(self):
        """Return the current (x, y) position as a tuple."""
        return (self.x, self.y)

    @property
    def location(self):
        """Alias of ``position``: the current (x, y) tuple."""
        return (self.x, self.y)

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
                    and self.position == order.restaurant_pos):
                self.state = STATE_DELIVERING
                order.status = DELIVERING
                self._record(EVENT_ARRIVED, order.id)
                continue
            if (self.state == STATE_DELIVERING
                    and self.position == order.customer_pos):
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
        """Advance the rider by one tick.

        Applies pending transitions, moves up to ``speed`` units along the
        street grid toward the current target, then applies arrival transitions.

        Returns:
            None
        """
        self.sync_state()
        target = self.target()
        if target is None:
            return
        self.x, self.y = PathPlanner.next_position(self.position, target,
                                                   self.speed)
        self.special_case = PathPlanner.is_directly_aligned(self.position,
                                                            target)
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
