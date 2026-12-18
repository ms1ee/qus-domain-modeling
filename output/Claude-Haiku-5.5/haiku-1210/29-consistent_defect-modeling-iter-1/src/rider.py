"""Rider model: state machine, movement and event logging."""

import globalvar
from path_planner import PathPlanner

RIDER_SPEED = 20
INITIAL_X = 400
INITIAL_Y = 400

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_LABELS = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves along streets and serves assigned orders.

    Orders are served in assignment order (FIFO). An order is assigned by
    appending it to ``rider.orders``; the rider picks this up on its next
    :meth:`move` call and logs an ``accepted_order`` event.

    Log entries (``rider.log``) are dictionaries with at least the keys
    ``"event"`` and ``"order_id"``. Events:
        * ``spawn`` - rider created
        * ``accepted_order`` - order assigned to the rider
        * ``arrived_at_merchant`` - rider reached the restaurant
        * ``delivered_to_customer`` - order delivered and completed
    """

    def __init__(self, rider_id, x=INITIAL_X, y=INITIAL_Y, speed=RIDER_SPEED):
        """Create an idle rider.

        Args:
            rider_id: Unique integer identifier.
            x: Initial x coordinate (default 400).
            y: Initial y coordinate (default 400).
            speed: Movement speed in units per tick (default 20).
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._accepted_ids = set()
        self._record("spawn", None)

    @staticmethod
    def _now():
        """Return the current simulated tick."""
        return globalvar.get_value("current_time", 0)

    def _record(self, event, order_id):
        """Append a log entry describing the current rider status."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    @property
    def position(self):
        """Return the current ``(x, y)`` position."""
        return self.x, self.y

    def active_orders(self):
        """Return orders that are assigned and not yet completed, in order."""
        return [order for order in self.orders if order.status != "completed"]

    def is_idle(self):
        """Return True if the rider has no active orders."""
        return not self.active_orders()

    def distance_to(self, x, y):
        """Return the Euclidean distance from the rider to ``(x, y)``."""
        return _PLANNER.euclidean_distance(self.x, self.y, x, y)

    def sync_state(self):
        """Derive ``state`` and ``special_case`` from the active order list.

        Used both during normal movement and as a consistency repair step.
        """
        active = self.active_orders()
        if not active:
            self.state = STATE_IDLE
            self.special_case = False
        elif active[0].status == "assigned":
            self.state = STATE_PICKING_UP
        else:
            self.state = STATE_DELIVERING

    def _register_new_orders(self):
        """Log an ``accepted_order`` event for every newly assigned order."""
        for order in self.orders:
            if order.id not in self._accepted_ids:
                self._accepted_ids.add(order.id)
                self._record("accepted_order", order.id)

    def _handle_arrival(self, order):
        """Process arrival at the restaurant or at the customer."""
        now = self._now()
        if order.status == "assigned":
            order.mark_picked_up(now)
            self.sync_state()
            self._record("arrived_at_merchant", order.id)
        else:
            order.complete(now)
            self._record("delivered_to_customer", order.id)
            self.sync_state()

    def move(self):
        """Advance the rider by one tick.

        Performs the following steps:
            1. Log any newly accepted orders.
            2. Select the first active order as the current job.
            3. Move toward the restaurant (picking up) or the customer
               (delivering) using the grid path planner.
            4. Handle arrival and the associated state transition.
        """
        self._register_new_orders()
        active = self.active_orders()
        if not active:
            self.sync_state()
            return
        current = active[0]
        self.sync_state()
        if self.state == STATE_PICKING_UP:
            target = current.restaurant_pos
        else:
            target = current.customer_pos
        if self.position != target:
            self.x, self.y = _PLANNER.next_position(
                self.x, self.y, target[0], target[1], self.speed)
            self.special_case = _PLANNER.is_directly_aligned(
                self.x, self.y, target[0], target[1])
        if self.position == target:
            self._handle_arrival(current)

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": list(self.log),
        }
