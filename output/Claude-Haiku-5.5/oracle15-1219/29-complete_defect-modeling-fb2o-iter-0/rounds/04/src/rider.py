"""Rider entity: movement, state transitions and event logging.

State machine:
    IDLE (0)        -> PICKING_UP (1) when an order is assigned.
    PICKING_UP (1)  -> DELIVERING (2) on arrival at the restaurant.
    DELIVERING (2)  -> IDLE (0) on arrival at the customer.

Only the rider id and idle status are set on creation. Position and speed
remain unset (None) until the rider first moves, at which point it is
placed at the depot with the configured speed.
"""

import logging

from config import CONFIG
from globalvar import get_value
from path_planner import PathPlanner, manhattan

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


def _current_tick():
    """Return the simulated clock value stored in the global store."""
    tick = get_value("current_tick", 0)
    return int(tick) if tick is not None else 0


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current position in map units, or None before the first move.
            ``position`` and ``location`` expose the point as a tuple.
        speed: Distance covered per tick, or None before the first move.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; index 0 is the active order.
        special_case: True while moving straight toward a target directly
            above or below the rider.
        log: List of status-event dictionaries with keys including
            ``"event"`` and ``"order_id"``.
    """

    def __init__(self, rider_id):
        """Create an idle rider. Position and speed start unset.

        Args:
            rider_id: Unique identifier assigned by the system manager.
        """
        self.rider_id = int(rider_id)
        self.planner = PathPlanner()
        self.x = None
        self.y = None
        self.speed = None
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.distance_travelled = 0
        self.log = []
        self._record("spawn", None)

    @property
    def is_placed(self):
        """True once the rider has a position."""
        return self.x is not None and self.y is not None

    @property
    def position(self):
        """Current ``(x, y)`` position as a tuple (values may be None)."""
        return (self.x, self.y)

    @position.setter
    def position(self, value):
        """Set the position from an ``(x, y)`` pair."""
        self.x, self.y = int(value[0]), int(value[1])

    @property
    def location(self):
        """Alias of :attr:`position`."""
        return self.position

    @location.setter
    def location(self, value):
        """Alias setter for :attr:`position`."""
        self.position = value

    def _initialise_motion(self):
        """Place an unplaced rider at the depot and set the default speed."""
        if not self.is_placed:
            depot_x, depot_y = CONFIG["depot"]
            self.x = int(depot_x)
            self.y = int(depot_y)
        if self.speed is None:
            self.speed = int(CONFIG["rider_speed"])

    def _record(self, event, order_id):
        """Append a status event to the rider log."""
        self.log.append(
            {
                "tick": _current_tick(),
                "event": event,
                "order_id": order_id,
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def current_target(self):
        """Return the active destination, or None when there is none."""
        if not self.orders:
            return None
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            return order.res_pos
        if self.state == STATE_DELIVERING:
            return order.cus_pos
        return None

    def move(self):
        """Advance the rider by one tick.

        Handles state transitions and their log entries. Riders are not
        blocked by each other, so no deadlock can occur.

        Returns:
            List of Order objects completed during this tick.
        """
        completed = []
        if self.state != STATE_IDLE and not self.orders:
            logger.warning("Rider %s had state %s without orders; "
                           "resetting to idle.", self.rider_id, self.state)
            self.state = STATE_IDLE
            self.special_case = False

        if self.state == STATE_IDLE:
            if not self.orders:
                return completed
            self.state = STATE_PICKING_UP
            self._record("accepted_order", self.orders[0].id)

        self._initialise_motion()
        order = self.orders[0]
        target = self.current_target()
        before = (self.x, self.y)
        self.x, self.y, self.special_case = self.planner.step(
            self.x, self.y, target[0], target[1], self.speed
        )
        self.distance_travelled += manhattan(before, (self.x, self.y))

        if (self.x, self.y) != tuple(target):
            return completed

        tick = _current_tick()
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.mark_picked_up(tick)
            self._record("arrived_at_merchant", order.id)
        else:
            self.orders.pop(0)
            order.complete(tick)
            self._record("delivered_to_customer", order.id)
            completed.append(order)
            self.state = STATE_IDLE
            self.special_case = False
        return completed

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }
