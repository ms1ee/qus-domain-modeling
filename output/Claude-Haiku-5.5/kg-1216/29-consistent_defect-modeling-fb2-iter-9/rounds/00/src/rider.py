"""Rider model: state machine, movement and order-event logging.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (en route to the restaurant)
    2 - delivering (en route to the customer)
"""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0, 1 or 2).
        orders: All orders ever assigned, including completed ones.
        special_case: True while directly above or below the target.
        log: List of event dictionaries with keys ``"event"``,
            ``"order_id"``, ``"tick"``, ``"x"``, ``"y"`` and ``"state"``.
    """

    def __init__(self, rider_id):
        """Create a rider at the configured start position, state idle.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = rider_id
        start = globalvar.get_value("start_position") or (400, 400)
        self.x, self.y = int(start[0]), int(start[1])
        self.speed = int(globalvar.get_value("rider_speed") or 20)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    def _tick(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick") or 0

    def _record(self, event, order_id):
        """Append an event to the rider log.

        Args:
            event: Event name, e.g. ``"accepted_order"``.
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

    def move(self):
        """Advance the rider by one tick.

        Handles the state transitions:
            * idle -> picking up when an order is assigned ("accepted_order")
            * picking up -> delivering on arrival at the restaurant
              ("arrived_at_merchant")
            * delivering -> picking up (next order) or idle when the order is
              delivered ("delivered_to_customer")
        """
        tick_now = self._tick()
        for order in self.pending_orders():
            if not order.accepted_logged:
                order.accepted_logged = True
                self._record("accepted_order", order.id)

        if self.state == IDLE:
            if not self.has_pending_orders():
                return
            self.state = PICKING_UP

        target = self.current_target()
        if target is None:
            self.state = IDLE
            return

        self.x, self.y, self.special_case = self._planner.next_position(
            self.x, self.y, target[0], target[1], self.speed)

        if (self.x, self.y) != target:
            return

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
