"""Rider model: state machine, movement and delivery bookkeeping.

State transitions:
    Idle (0)        -> Picking Up (1)  when an assigned order is accepted
    Picking Up (1)  -> Delivering (2)  on arriving at the restaurant
    Delivering (2)  -> Picking Up (1)  on completing a delivery with more
                                        orders queued, otherwise -> Idle (0)

Orders are assigned by appending them to ``Rider.orders``. Every transition
and key event is appended to ``Rider.log``.
"""

import logging

import globalvar
from constants import (
    ORDER_ASSIGNED,
    ORDER_COMPLETED,
    ORDER_DELIVERING,
    ORDER_PENDING,
    ORDER_PICKING_UP,
    RIDER_START_X,
    RIDER_START_Y,
    STATE_DELIVERING,
    STATE_IDLE,
    STATE_PICKING_UP,
)
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

# Initial speed of a newly created rider (PRD 2.1), in units per tick.
RIDER_INITIAL_SPEED = 10

_PLANNER = PathPlanner()


def _current_tick():
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("current_tick", 0) or 0)


class Rider:
    """A delivery rider that moves on the grid and serves assigned orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: All orders assigned to this rider (completed ones are kept
            as delivery history).
        special_case: True while moving straight toward an aligned target.
        log: List of event dictionaries with keys "event" and "order_id"
            plus tick and position details.
    """

    def __init__(self, rider_id):
        """Create a rider at the default start location.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = int(rider_id)
        self.x = RIDER_START_X
        self.y = RIDER_START_Y
        self.speed = RIDER_INITIAL_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._record("spawn", None)
        logger.info("Rider %d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    @property
    def position(self):
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @property
    def location(self):
        """Return the current (x, y) location (PRD name for position)."""
        return (self.x, self.y)

    @location.setter
    def location(self, value):
        """Set the current location from an (x, y) pair."""
        self.x, self.y = int(value[0]), int(value[1])

    @property
    def status(self):
        """Return the rider status (0 idle, 1 picking up, 2 delivering)."""
        return self.state

    @status.setter
    def status(self, value):
        """Set the rider status."""
        self.state = int(value)

    def active_orders(self):
        """Return orders that have not been completed yet."""
        return [o for o in self.orders if o.status != ORDER_COMPLETED]

    def current_order(self):
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def is_idle(self):
        """Return True if the rider is idle and has no active orders."""
        return self.state == STATE_IDLE and not self.active_orders()

    def _record(self, event, order_id, **extra):
        """Append an event entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        entry.update(extra)
        self.log.append(entry)

    def _target_for(self, order):
        """Return the destination point for the rider's current state."""
        if self.state == STATE_PICKING_UP:
            return order.restaurant_pos
        return order.customer_pos

    def _accept_order(self, order):
        """Begin picking up ``order`` (pending or assigned)."""
        if order.rider_id is None:
            order.rider_id = self.rider_id
        order.status = ORDER_PICKING_UP
        self.state = STATE_PICKING_UP
        self._record("accepted_order", order.id)
        logger.info("Rider %d accepted order %d", self.rider_id, order.id)

    def _accept_next_order(self):
        """Move from idle to picking up if an assigned order is waiting."""
        order = self.current_order()
        if order is not None and order.status in (ORDER_PENDING, ORDER_ASSIGNED):
            self._accept_order(order)

    def _handle_arrival(self, order, tick):
        """Apply state transitions when the rider reaches its target."""
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = ORDER_DELIVERING
            self._record("arrived_at_merchant", order.id)
            logger.info("Rider %d picked up order %d", self.rider_id, order.id)
            return

        if self.state == STATE_DELIVERING:
            order.complete(tick)
            self._record("delivered_to_customer", order.id, time_taken=order.time_taken)
            logger.info(
                "Rider %d delivered order %d in %d ticks",
                self.rider_id, order.id, order.time_taken,
            )
            next_order = self.current_order()
            if next_order is not None and next_order.status in (ORDER_PENDING, ORDER_ASSIGNED):
                self._accept_order(next_order)
            else:
                self.state = STATE_IDLE

    def move(self):
        """Advance the rider by one tick.

        Handles idle -> picking up transitions, moves along the street grid
        toward the current target and applies arrival transitions.
        """
        tick = _current_tick()
        if self.state == STATE_IDLE:
            self._accept_next_order()

        order = self.current_order()
        if order is None or self.state == STATE_IDLE:
            return

        target = self._target_for(order)
        if (self.x, self.y) != target:
            self.x, self.y, self.special_case = _PLANNER.next_position(
                self.x, self.y, target[0], target[1], self.speed
            )
        if (self.x, self.y) == target:
            self.special_case = False
            self._handle_arrival(order, tick)

    def __repr__(self):
        return (
            f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
            f"state={self.state}, orders={len(self.orders)})"
        )
