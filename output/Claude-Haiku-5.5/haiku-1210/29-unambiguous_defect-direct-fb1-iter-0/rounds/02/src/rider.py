"""Rider model: state machine, movement and order execution.

A rider is either idle (0), picking up (1, heading to a restaurant) or
delivering (2, heading to a customer). Orders are appended to ``orders``;
the first entry is the active order. Every notable event is recorded in
``log`` as a dictionary with at least the keys ``"event"`` and
``"order_id"``.
"""

import logging

import globalvar
from constants import (
    SPAWN_POINTS,
    STATE_DELIVERING,
    STATE_IDLE,
    STATE_PICKING_UP,
)
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

# Upper bound on pickup/delivery transitions handled in a single tick.
MAX_TRANSITIONS_PER_TICK = 4


class Rider:
    """A delivery rider moving on the street grid."""

    def __init__(self, rider_id):
        """Create a rider placed on a road.

        Args:
            rider_id: Unique positive integer identifier.

        Events:
            Logs a ``"spawn"`` entry.
        """
        self.rider_id = int(rider_id)
        spawn_x, spawn_y = SPAWN_POINTS[(self.rider_id - 1) % len(SPAWN_POINTS)]
        self.x = spawn_x
        self.y = spawn_y
        self.speed = int(globalvar.get_setting("default_speed"))
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.path = []
        self.target = None
        self._accepted_ids = set()
        self._planner = PathPlanner()
        self._log("spawn", None)

    @property
    def position(self):
        """Return the current (x, y) position."""
        return (self.x, self.y)

    def _now(self):
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    def _log(self, event, order_id):
        """Append a status-change record to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)

    def current_order(self):
        """Return the active order (first in the list) or None."""
        return self.orders[0] if self.orders else None

    def _plan(self, target):
        """Compute a street route from the current position to ``target``."""
        self.target = target
        self.path = self._planner.plan(self.position, target)
        self.special_case = not PathPlanner.is_street(self.x, self.y)

    def _become_idle(self):
        """Reset the rider to the idle state with no route."""
        self.state = STATE_IDLE
        self.path = []
        self.target = None
        self.special_case = False

    def _start_pickup(self):
        """Transition to picking up the active order and plan the route."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._plan(order.res_pos)

    def accept_pending_orders(self):
        """Log newly assigned orders and start work if the rider is idle.

        Idle (0) -> Picking Up (1) happens here as soon as an order is
        assigned.
        """
        for order in self.orders:
            if order.id not in self._accepted_ids:
                self._accepted_ids.add(order.id)
                self._log("accepted_order", order.id)
        if self.state == STATE_IDLE and self.orders:
            self._start_pickup()

    def _arrive(self):
        """Handle arrival at the current route target.

        Picking Up -> Delivering when the restaurant is reached; Delivering
        -> Idle (or the next pickup) when the customer is reached.
        """
        order = self.current_order()
        if order is None:
            self._become_idle()
            return

        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self._log("arrived_at_merchant", order.id)
            self._plan(order.cus_pos)
        elif self.state == STATE_DELIVERING:
            self.orders.pop(0)
            order.complete(self._now())
            self._accepted_ids.discard(order.id)
            fee = int(globalvar.get_setting("delivery_fee"))
            globalvar.set_value(
                "funds", int(globalvar.get_value("funds", 0)) + fee
            )
            self._log("delivered_to_customer", order.id)
            if self.orders:
                self._start_pickup()
            else:
                self._become_idle()
        else:
            self._start_pickup()

    def _step(self, budget):
        """Move toward the next path point using at most ``budget`` units.

        Movement is performed along x first, then along y, so diagonal
        offsets (only possible when off-lattice) are handled gracefully.

        Returns:
            Remaining budget after the movement.
        """
        next_x, next_y = self.path[0]
        dx = next_x - self.x
        dy = next_y - self.y

        move_x = min(abs(dx), budget)
        self.x += move_x if dx > 0 else -move_x
        budget -= move_x

        move_y = min(abs(dy), budget)
        self.y += move_y if dy > 0 else -move_y
        budget -= move_y

        if self.x == next_x and self.y == next_y:
            self.path.pop(0)
        return budget

    def move(self):
        """Advance the rider by one tick.

        Moves up to ``speed`` units along the planned street route, and
        processes arrivals (state transitions and log entries) as they occur.
        """
        if not self.orders:
            self._become_idle()
            return

        self.accept_pending_orders()
        budget = self.speed
        transitions = 0
        while True:
            if self.path:
                if budget <= 0:
                    break
                budget = self._step(budget)
                continue
            if not self.orders or transitions >= MAX_TRANSITIONS_PER_TICK:
                break
            transitions += 1
            self._arrive()

    def recover(self):
        """Restore a consistent state after an unexpected error."""
        self.path = []
        self.target = None
        if not self.orders:
            self._become_idle()
            return
        if self.state not in (STATE_PICKING_UP, STATE_DELIVERING):
            self.state = STATE_PICKING_UP
        self._accepted_ids.update(o.id for o in self.orders)
        order = self.orders[0]
        if self.state == STATE_DELIVERING:
            order.status = "delivering"
            self._plan(order.cus_pos)
        else:
            order.status = "picking_up"
            self._plan(order.res_pos)

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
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
