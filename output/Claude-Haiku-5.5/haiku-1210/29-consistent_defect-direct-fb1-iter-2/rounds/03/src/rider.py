"""Rider model: state transitions, street movement, and event logging."""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

RIDER_SPEED = 10
SPAWN_X = 400
SPAWN_Y = 400

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current coordinates.
        speed: Distance covered per tick (initial value 10 units/tick).
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: All orders ever assigned (completed orders are kept as history).
            An order is assigned by appending it here; ``move`` adopts any
            newly appended pending order.
        special_case: True while the rider is directly above/below its target
            or is waiting for a path conflict to clear.
        log: Chronological list of event dictionaries. Each entry contains
            "event", "order_id", "tick", "x", "y" and "state".
    """

    def __init__(self, rider_id):
        """Create a rider at the spawn point (400, 400) in idle state.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = rider_id
        self.x = SPAWN_X
        self.y = SPAWN_Y
        self.speed = RIDER_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._log_event("spawn", None)

    def position(self):
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @staticmethod
    def _current_tick():
        tick = globalvar.get_value("tick")
        return tick if isinstance(tick, int) else 0

    def _log_event(self, event, order_id):
        """Append an event entry to the rider's log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": self._current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def active_orders(self):
        """Return orders that have not yet been completed."""
        return [order for order in self.orders if order.status != "completed"]

    def current_order(self):
        """Return the order currently being served, or None if idle."""
        for order in self.orders:
            if order.status != "completed":
                return order
        return None

    def _sync_state(self):
        """Derive the rider's state from its current order."""
        current = self.current_order()
        if current is None:
            self.state = STATE_IDLE
        elif current.status == "delivering":
            self.state = STATE_DELIVERING
        else:
            self.state = STATE_PICKING_UP

    def _adopt_pending_orders(self):
        """Accept every order appended to ``self.orders`` that is still pending.

        Each adopted order becomes "assigned", the rider's state is updated,
        and an "accepted_order" event is logged.
        """
        for order in self.orders:
            if order.status == "pending":
                order.status = "assigned"
                order.rider_id = self.rider_id
                self._sync_state()
                self._log_event("accepted_order", order.id)
                logger.info("Rider %s accepted order %s",
                            self.rider_id, order.id)

    def accept_order(self, order):
        """Accept an order: append it to the rider's list and update state.

        The order is queued behind any active orders. An idle rider switches to
        the picking-up state immediately.

        Args:
            order: An ``Order`` instance to accept.
        """
        if order in self.orders:
            return
        order.rider_id = self.rider_id
        self.orders.append(order)
        self._adopt_pending_orders()

    def _is_blocked(self, position):
        """Return True if a lower-ID active rider occupies ``position``.

        Only lower-ID riders can block, so the lowest-ID active rider never
        waits and no circular wait (deadlock) can form.
        """
        for other in globalvar.get_value("riders") or []:
            if other is self or other.rider_id > self.rider_id:
                continue
            if other.state != STATE_IDLE and other.position() == position:
                return True
        return False

    def _arrive(self, order):
        """Handle arrival at the restaurant or the customer."""
        if order.status == "assigned":
            order.status = "delivering"
            self._sync_state()
            self._log_event("arrived_at_merchant", order.id)
            logger.info("Rider %s picked up order %s", self.rider_id, order.id)
        elif order.status == "delivering":
            order.complete(self._current_tick())
            self._sync_state()
            self._log_event("delivered_to_customer", order.id)
            logger.info("Rider %s delivered order %s", self.rider_id, order.id)

    def move(self):
        """Advance the rider by one tick.

        First adopts any newly appended pending orders. Then moves up to
        ``speed`` units toward the current target along streets. Arrival at
        the restaurant switches the state to delivering; arrival at the
        customer completes the order and returns the rider to the next queued
        order or to idle.
        """
        self._adopt_pending_orders()

        order = self.current_order()
        if order is None:
            if self.state != STATE_IDLE:
                self._sync_state()
            return

        target = order.res_pos if order.status == "assigned" else order.cus_pos
        if self.position() != target:
            next_pos = PathPlanner.next_step(self.position(), target, self.speed)
            if self._is_blocked(next_pos):
                self.special_case = True
                return
            self.x, self.y = next_pos
        self.special_case = self.x == target[0] and self.y != target[1]

        if self.position() == target:
            self._arrive(order)

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={STATE_NAMES.get(self.state, self.state)})")
