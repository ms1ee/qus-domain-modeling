"""Rider model: movement, state transitions and event logging.

State machine:
    IDLE (0) -> PICKING_UP (1) when an order is appended and accepted
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant
    DELIVERING (2) -> IDLE (0) on delivery (or PICKING_UP for the next order)
"""

import logging

import globalvar
from config import DEFAULT_CONFIG
from path_planner import DEFAULT_PLANNER

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


def _current_config():
    """Return the active configuration, falling back to the defaults."""
    cfg = globalvar.get_value("config")
    return cfg if cfg else DEFAULT_CONFIG


class Rider:
    """A delivery rider that moves on the grid and serves assigned orders."""

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider.

        Args:
            rider_id: Unique integer identifier.
            x: Initial x coordinate (defaults to configured start position).
            y: Initial y coordinate (defaults to configured start position).
            speed: Units per tick (defaults to configured speed).
        """
        cfg = _current_config()
        self.rider_id = int(rider_id)
        self.x = int(cfg["rider_start_x"] if x is None else x)
        self.y = int(cfg["rider_start_y"] if y is None else y)
        self.speed = int(cfg["rider_speed"] if speed is None else speed)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.log = []
        self.planner = DEFAULT_PLANNER
        self.max_wait_ticks = int(cfg.get("max_wait_ticks", 2))
        self._wait_ticks = 0
        self._record(EVENT_SPAWN, None)
        logger.debug("Rider %d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    @property
    def position(self):
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    def state_name(self):
        """Return a human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_target(self):
        """Return the coordinates the rider is currently heading to.

        Returns:
            tuple or None: Restaurant or customer position, None when idle.
        """
        if self.state == IDLE or not self.orders:
            return None
        order = self.orders[0]
        return order.restaurant if self.state == PICKING_UP else order.customer

    def move(self):
        """Advance the rider by one tick.

        Handles order acceptance, movement along the planned route, arrival
        at the restaurant, delivery to the customer and state transitions.
        Movement is yielded for up to ``max_wait_ticks`` ticks when the next
        cell is occupied by another rider (conflict avoidance); the wait limit
        prevents deadlocks.
        """
        if self.state == IDLE:
            if not self.orders:
                return
            self._begin_leg(PICKING_UP)

        if self.route:
            if self._is_blocked():
                self._wait_ticks += 1
                logger.debug("Rider %d yields (wait %d)", self.rider_id, self._wait_ticks)
                return
            self._wait_ticks = 0
            self.x, self.y, self.route = self.planner.advance(
                self.x, self.y, self.route, self.speed)

        if self.state != IDLE and not self.route:
            self._arrive()

    def _is_blocked(self):
        """Check whether the next step would enter a cell held by another rider.

        Returns:
            bool: True when the rider should wait this tick.
        """
        if self._wait_ticks >= self.max_wait_ticks:
            return False
        nx, ny, _ = self.planner.advance(self.x, self.y, self.route, self.speed)
        if (nx, ny) == (self.x, self.y):
            return False
        for other in globalvar.get_value("riders", []) or []:
            if other is self:
                continue
            if (other.x, other.y) == (nx, ny):
                return True
        return False

    def _set_route(self, target):
        """Plan a route from the current position to the target.

        Args:
            target: ``(x, y)`` destination.
        """
        self.route = self.planner.build_route(self.position, target)
        self.special_case = self.x == target[0] or self.y == target[1]
        self._wait_ticks = 0

    def _begin_leg(self, new_state):
        """Start a pickup leg for the first order in the queue.

        Args:
            new_state: Should be PICKING_UP.
        """
        self.state = PICKING_UP
        order = self.orders[0]
        order.status = "picking_up"
        self._record(EVENT_ACCEPTED, order.id)
        self._set_route(order.restaurant)

    def _arrive(self):
        """Handle arrival at the current target (restaurant or customer)."""
        if self.state == PICKING_UP:
            order = self.orders[0]
            self.state = DELIVERING
            order.status = "delivering"
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
            self._set_route(order.customer)
        elif self.state == DELIVERING:
            order = self.orders.pop(0)
            order.complete(globalvar.get_value("tick", 0))
            self._record(EVENT_DELIVERED, order.id)
            if self.orders:
                self._begin_leg(PICKING_UP)
            else:
                self.state = IDLE
                self.route = []
                self.special_case = False
                self._wait_ticks = 0

    def _record(self, event, order_id):
        """Append a status-change entry to the rider's log.

        Args:
            event: One of the event names (spawn, accepted_order, ...).
            order_id: Related order identifier or None.
        """
        entry = {
            "time": globalvar.get_value("tick", 0),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)

    def to_dict(self):
        """Return a JSON-serializable representation of the rider.

        Returns:
            dict: Rider data including assigned order identifiers.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "log": list(self.log),
        }
