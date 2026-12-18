"""Rider model: state machine, movement and event logging.

Rider states:
    0 = idle, 1 = picking up (heading to restaurant),
    2 = delivering (heading to customer).

Events recorded in Rider.log:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer".
"""

import logging
import random

import config
import globalvar
from order_model import (
    STATUS_DELIVERING,
    STATUS_PICKING_UP,
)
from path_planner import PathPlanner, is_on_street, manhattan, random_road_point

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

_planner = PathPlanner()


class Rider:
    """A delivery rider that moves on the grid and serves assigned orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: List of assigned orders; orders[0] is the active one.
        special_case: True while the rider is off-street (special handling).
        log: List of event dictionaries with keys "event", "order_id",
            "tick", "x", "y", "state", "rider_id".
        distance_travelled: Total units moved.
    """

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider on a street with an idle status.

        Args:
            rider_id: Unique integer identifier.
            x: Optional starting x (must be on a street if given).
            y: Optional starting y (must be on a street if given).
            speed: Optional speed in units per tick; random if omitted.

        Raises:
            ValueError: If rider_id is not an integer or speed is invalid.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise ValueError("rider_id must be an integer")
        self.rider_id = rider_id
        if x is None or y is None:
            x, y = random_road_point()
        self.x = int(x)
        self.y = int(y)
        if speed is None:
            speed = random.randint(config.MIN_RIDER_SPEED,
                                   config.MAX_RIDER_SPEED)
        if int(speed) <= 0:
            raise ValueError("speed must be positive")
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.distance_travelled = 0
        self.planner = _planner
        self._record(EVENT_SPAWN, None)

    @property
    def status_name(self):
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def _record(self, event, order_id):
        """Append an event to the rider log and return the entry."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": globalvar.get_value("tick", 0),
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "rider_id": self.rider_id,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s (order %s)", self.rider_id, event, order_id)
        return entry

    def pending_targets(self):
        """Return the ordered list of destinations still to be visited.

        Returns:
            List of (x, y) positions: restaurant then customer for each order,
            except that a rider already delivering skips its restaurant stop.
        """
        targets = []
        for index, order in enumerate(self.orders):
            if index == 0 and self.state == STATE_DELIVERING:
                targets.append(order.cus_pos)
            else:
                targets.append(order.res_pos)
                targets.append(order.cus_pos)
        return targets

    def move(self):
        """Advance the rider by one tick.

        Handles idle -> picking up transitions when an order is present,
        movement along the street network, and the picking up -> delivering
        and delivering -> idle (or next order) transitions on arrival.

        Returns:
            List of log entries generated during this tick.
        """
        events = []
        if not self.orders:
            if self.state != STATE_IDLE:
                self.state = STATE_IDLE
            self.special_case = False
            return events

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            first = self.orders[0]
            first.set_status(STATUS_PICKING_UP)
            events.append(self._record(EVENT_ACCEPTED, first.id))

        order = self.orders[0]
        target = order.res_pos if self.state == STATE_PICKING_UP else order.cus_pos
        new_x, new_y, moved = self.planner.step(
            self.x, self.y, target[0], target[1], self.speed)
        self.x, self.y = new_x, new_y
        self.distance_travelled += moved
        order.distance += moved
        self.special_case = not is_on_street(self.x, self.y)

        if (self.x, self.y) == tuple(target):
            events.extend(self._on_arrival())
        return events

    def _on_arrival(self):
        """Handle arrival at the current target and return new log entries."""
        events = []
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.set_status(STATUS_DELIVERING)
            events.append(self._record(EVENT_ARRIVED, order.id))
        else:
            order.complete()
            self.orders.pop(0)
            events.append(self._record(EVENT_DELIVERED, order.id))
            if self.orders:
                self.state = STATE_PICKING_UP
                following = self.orders[0]
                following.set_status(STATUS_PICKING_UP)
                events.append(self._record(EVENT_ACCEPTED, following.id))
            else:
                self.state = STATE_IDLE
                self.special_case = False
        return events

    def distance_to(self, point):
        """Return the Manhattan distance from the rider to a point."""
        return manhattan((self.x, self.y), point)

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "status": self.status_name,
            "order_ids": [order.id for order in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
        }
