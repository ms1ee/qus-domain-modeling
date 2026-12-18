"""Rider model: state, orders, movement and event logging."""

import logging
import random

from globalvar import get_value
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
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

MIN_SPEED = 50
MAX_SPEED = 100

# A rider is considered "near" a restaurant or customer when the Manhattan
# distance to that location is within half a grid cell.
ARRIVAL_RADIUS = 50


class Rider:
    """A delivery rider moving on the street grid.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current integer coordinates (0-800), always on a street.
        speed: Movement budget in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; ``orders[0]`` is the one being served.
        special_case: True when the rider is directly above/below/left/right
            of its current target.
        log: List of dict entries describing key status changes.
    """

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider.

        Args:
            rider_id: Unique identifier.
            x: Optional starting x; a random road point is used if omitted.
            y: Optional starting y; a random road point is used if omitted.
            speed: Optional speed in units/tick; random in [50, 100] if omitted.
        """
        self.rider_id = int(rider_id)
        if x is None or y is None:
            x, y = PathPlanner.random_road_point()
        self.x = int(x)
        self.y = int(y)
        if speed is None:
            speed = random.randint(MIN_SPEED, MAX_SPEED)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._record(EVENT_SPAWN, None)

    @property
    def position(self):
        """Return the current position as a tuple ``(x, y)``."""
        return (self.x, self.y)

    def assign_order(self, order):
        """Attach an order to this rider.

        Args:
            order: An ``order_model.Order`` instance.
        """
        self.orders.append(order)
        order.assign_to(self.rider_id)

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        entry = {
            "time": get_value("tick") or 0,
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)

    def _is_near(self, location):
        """Return True if the rider is within the arrival radius of ``location``."""
        return PathPlanner.manhattan(self.position, location) <= ARRIVAL_RADIUS

    @staticmethod
    def _current_target(order, state):
        """Return the street destination for the given order and state."""
        if state == STATE_PICKING_UP:
            return order.pickup_point
        return order.dropoff_point

    def move(self):
        """Advance the rider by one tick.

        Handles the idle → picking up transition when an order is present,
        moves along streets using up to ``speed`` units, and performs the
        picking up → delivering and delivering → idle (or next order)
        transitions when the rider is near the restaurant or customer.
        """
        budget = self.speed
        if self.state == STATE_IDLE and self.orders:
            self.state = STATE_PICKING_UP
            self._record(EVENT_ACCEPTED, self.orders[0].id)

        while budget > 0 and self.orders and self.state != STATE_IDLE:
            order = self.orders[0]
            location = order.res_pos if self.state == STATE_PICKING_UP else order.cus_pos
            if self._is_near(location):
                self._handle_arrival(order)
                continue
            target = self._current_target(order, self.state)
            self.special_case = self.x == target[0] or self.y == target[1]
            new_pos, used = PathPlanner.advance(self.position, target, budget)
            if used <= 0:
                logger.warning("Rider %s could not progress toward %s",
                               self.rider_id, target)
                break
            self.x, self.y = new_pos
            budget -= used

    def _handle_arrival(self, order):
        """Process arrival at the restaurant or the customer."""
        tick = get_value("tick") or 0
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.mark_picked_up(tick)
            self._record(EVENT_ARRIVED, order.id)
        else:
            self.orders.pop(0)
            order.mark_completed(tick)
            self._record(EVENT_DELIVERED, order.id)
            self.state = STATE_PICKING_UP if self.orders else STATE_IDLE
            self.special_case = False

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
        }
