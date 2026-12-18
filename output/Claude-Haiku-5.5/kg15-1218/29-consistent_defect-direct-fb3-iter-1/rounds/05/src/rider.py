"""Rider model: movement, state transitions and event logging.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (en route to the restaurant)
    2 - delivering (en route to the customer)
"""

import logging

from globalvar import get_value, set_value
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

# Initial rider attributes (PRD section 2.1): speed 10 units/tick,
# spawn location (400, 400), status 0 (idle).
RIDER_SPEED = 10
SPAWN_X = 400
SPAWN_Y = 400


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: All orders assigned to this rider, including completed ones.
        special_case: True when directly above or below the target.
        distance_travelled: Total distance covered so far.
        log: List of event dictionaries with exactly the keys "event" and
            "order_id".
        details: List of richer event records with keys "event", "order_id",
            "time", "x", "y", "state" (used for the riders report).
    """

    def __init__(self, rider_id):
        """Create a rider idle at the spawn point (400, 400).

        The rider is registered in the global "riders" list.

        Args:
            rider_id: Unique integer identifier for the rider.
        """
        self.rider_id = int(rider_id)
        self.x = SPAWN_X
        self.y = SPAWN_Y
        self.speed = RIDER_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.distance_travelled = 0
        self.log = []
        self.details = []
        riders = get_value("riders")
        if riders is None:
            riders = []
            set_value("riders", riders)
        if self not in riders:
            riders.append(self)
        self._record("spawn", None)

    @property
    def location(self):
        """Return the current position as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    @property
    def position(self):
        """Return the current position as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    @property
    def pos(self):
        """Return the current position as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    @property
    def status(self):
        """Return the current status (0 idle, 1 picking up, 2 delivering)."""
        return self.state

    def _now(self):
        """Return the current simulation tick."""
        return get_value("tick", 0)

    def _record(self, event, order_id):
        """Append an event to the rider log and the detailed history.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order identifier, or None.
        """
        self.log.append({"event": event, "order_id": order_id})
        self.details.append({
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        logger.debug("Rider %s event %s order=%s", self.rider_id, event, order_id)

    def active_orders(self):
        """Return orders that are not yet completed, in assignment order."""
        return [order for order in self.orders if order.status != "completed"]

    def current_order(self):
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def is_idle(self):
        """Return True when the rider is idle and has no active orders."""
        return self.state == STATE_IDLE and not self.active_orders()

    def _target(self, order):
        """Return the coordinates the rider is currently heading toward."""
        if self.state == STATE_PICKING_UP:
            return order.restaurant
        return order.customer

    def _start_pickup(self, order):
        """Transition from idle or delivering to picking up for an order.

        Args:
            order: The order to start picking up.
        """
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._record("accepted_order", order.id)

    def move(self):
        """Advance the rider by one tick.

        Handles the state transitions:
            Idle -> Picking up when an order is accepted.
            Picking up -> Delivering on arrival at the restaurant.
            Delivering -> Picking up (next order) or Idle on delivery.
        """
        order = self.current_order()
        if order is None:
            self.state = STATE_IDLE
            self.special_case = False
            return

        if self.state == STATE_IDLE:
            self._start_pickup(order)

        tx, ty = self._target(order)
        old_x, old_y = self.x, self.y
        new_x, new_y = PathPlanner.next_position(self.x, self.y, tx, ty, self.speed)
        self.distance_travelled += abs(new_x - old_x) + abs(new_y - old_y)
        self.x, self.y = new_x, new_y
        reached = (self.x, self.y) == (tx, ty)
        self.special_case = (not reached and self.x == tx)

        if not reached:
            return

        now = self._now()
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            order.pickup_time = now
            self._record("arrived_at_merchant", order.id)
        else:
            order.complete(now)
            self._record("delivered_to_customer", order.id)
            next_order = self.current_order()
            if next_order is not None:
                self._start_pickup(next_order)
            else:
                self.state = STATE_IDLE
                self.special_case = False

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider.

        Returns:
            Dictionary describing the rider and its history.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "orders": [order.id for order in self.orders],
            "log": list(self.details),
        }
