"""Rider entity: state machine, movement and order execution.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (en route to the restaurant)
    2 - delivering (en route to the customer)
"""

import logging

import globalvar
from config import SETTINGS
from order_model import STATUS_COMPLETED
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


class Rider:
    """A delivery rider that moves on the street grid and carries orders.

    Attributes:
        rider_id (int): Unique identifier.
        x, y (int): Current position.
        speed (int): Distance covered per tick.
        state (int): Current state (0, 1 or 2).
        orders (list[Order]): Assigned orders, including completed history.
        special_case (bool): True while moving directly toward a target
            that shares a street line with the rider.
        log (list[dict]): Status change records with keys ``event``,
            ``order_id``, ``time``, ``x``, ``y`` and ``state``.
        distance_travelled (int): Total units moved so far.
    """

    def __init__(self, rider_id):
        """Create a rider at the spawn point in the idle state.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = int(rider_id)
        self.x = SETTINGS["spawn_x"]
        self.y = SETTINGS["spawn_y"]
        self.speed = SETTINGS["rider_speed"]
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.distance_travelled = 0
        self._planner = PathPlanner()
        self._record("spawn", None)

    def _now(self):
        """Return the current simulation tick."""
        return globalvar.get_value("current_time", 0)

    def _record(self, event, order_id):
        """Append a status change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)

    def active_orders(self):
        """Return orders that are not yet completed, in assignment order."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def current_order(self):
        """Return the order currently being served, or None."""
        for order in self.orders:
            if order.status != STATUS_COMPLETED:
                return order
        return None

    @property
    def load(self):
        """Number of active (uncompleted) orders."""
        return len(self.active_orders())

    def accept_order(self, order):
        """Assign ``order`` to this rider.

        The order is appended to ``self.orders``. An idle rider moves to the
        picking-up state immediately.

        Args:
            order: The ``Order`` to assign.
        """
        order.assign_to(self.rider_id)
        self.orders.append(order)
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
        self._record("accepted_order", order.id)

    def move(self):
        """Advance the rider by one tick.

        Handles movement toward the current target and the state transitions
        on arrival at the restaurant and at the customer.
        """
        if self.state == STATE_IDLE:
            self.special_case = False
            return

        order = self.current_order()
        if order is None:
            self.state = STATE_IDLE
            self.special_case = False
            return

        if self.state == STATE_PICKING_UP:
            goal = order.restaurant_pos
        else:
            goal = order.customer_pos

        start = (self.x, self.y)
        self.special_case = self._planner.is_directly_aligned(start, goal)
        new_x, new_y = self._planner.advance(start, goal, self.speed)
        self.distance_travelled += abs(new_x - start[0]) + abs(new_y - start[1])
        self.x, self.y = new_x, new_y

        if (new_x, new_y) != goal:
            return

        if self.state == STATE_PICKING_UP:
            order.mark_arrived_at_merchant(self._now())
            self.state = STATE_DELIVERING
            self._record("arrived_at_merchant", order.id)
        else:
            order.mark_completed(self._now())
            self._record("delivered_to_customer", order.id)
            self.state = STATE_PICKING_UP if self.current_order() else STATE_IDLE

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
        }
