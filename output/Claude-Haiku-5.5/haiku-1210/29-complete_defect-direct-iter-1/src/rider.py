"""Rider model: state machine, street movement and event logging.

State transitions:
    Idle (0) -> Picking Up (1)  when an order is accepted
    Picking Up (1) -> Delivering (2)  on arrival at the restaurant
    Delivering (2) -> Idle (0)  on delivery to the customer
"""

import logging
from collections import deque

import config
import globalvar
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

TRAIL_MAXLEN = 5000


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement in map units per tick.
        state: One of STATE_IDLE, STATE_PICKING_UP, STATE_DELIVERING.
        orders: Assigned orders; the first entry is the active order.
        special_case: True while moving in a straight line or waiting
            for a conflict to clear.
        log: List of event dictionaries with keys including "event" and
            "order_id".
        trail: Recent positions, one entry per tick, used for route maps.
        path: Remaining waypoints of the current leg.
        wait_ticks: Consecutive ticks spent waiting on a conflict.
    """

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create an idle rider and log its spawn event.

        Args:
            rider_id: Unique rider identifier.
            x: Optional starting X coordinate (defaults to spawn point).
            y: Optional starting Y coordinate (defaults to spawn point).
            speed: Optional speed in units per tick.

        Raises:
            ValueError: If speed is not positive.
        """
        spawn_x, spawn_y = config.SETTINGS["rider_spawn"]
        self.rider_id = rider_id
        self.x = spawn_x if x is None else x
        self.y = spawn_y if y is None else y
        self.speed = speed if speed is not None else config.SETTINGS["rider_speed"]
        if self.speed <= 0:
            raise ValueError("Rider speed must be positive.")
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.trail = deque([(self.x, self.y)], maxlen=TRAIL_MAXLEN)
        self.path = deque()
        self.wait_ticks = 0
        self._record(EVENT_SPAWN, None)

    def pos(self):
        """Return the current position as a tuple ``(x, y)``."""
        return self.x, self.y

    def move(self):
        """Advance the rider by one tick.

        Handles order acceptance, movement along the planned route, arrival
        handling, state transitions and event logging.
        """
        try:
            self._advance_one_tick()
        finally:
            self.trail.append(self.pos())

    def _advance_one_tick(self):
        """Core per-tick logic used by :meth:`move`."""
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._start_order(self.orders[0])
        if not self.path:
            self._handle_arrival()
            if not self.path:
                return
        if self._is_blocked():
            self.wait_ticks += 1
            self.special_case = True
            if self.wait_ticks < config.SETTINGS["deadlock_wait_limit"]:
                return
            logger.warning("Rider #%s forced to proceed after waiting.", self.rider_id)
            self.wait_ticks = 0
        self._advance()
        if not self.path and self.state != STATE_IDLE:
            self._handle_arrival()

    def _tick(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick", 0)

    def _record(self, event, order_id):
        """Append an event entry to the rider log.

        Args:
            event: Event name (one of the EVENT_* constants).
            order_id: Related order number, or None.
        """
        entry = {
            "tick": self._tick(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider #%s %s order=%s", self.rider_id, event, order_id)

    def _other_positions(self):
        """Return the set of positions occupied by other riders."""
        riders = globalvar.get_value("riders", []) or []
        return {rider.pos() for rider in riders if rider is not self}

    def _set_route(self, goal):
        """Plan a route to ``goal`` avoiding conflicts with other riders.

        Args:
            goal: Destination point ``(x, y)``.
        """
        self.path = deque(PathPlanner.choose_path(self.pos(), goal, self._other_positions()))
        self.special_case = PathPlanner.is_straight(self.pos(), goal)
        self.wait_ticks = 0

    def _start_order(self, order):
        """Accept the order at the head of the queue and head to the restaurant.

        Args:
            order: The order to start.
        """
        self.state = STATE_PICKING_UP
        order.start_pickup()
        self._record(EVENT_ACCEPTED, order.id)
        self._set_route(order.res_center)

    def _handle_arrival(self):
        """Process reaching the end of the current leg.

        Arriving at the restaurant switches to delivering. Arriving at the
        customer completes the order and returns the rider to idle.
        """
        if not self.orders:
            self.state = STATE_IDLE
            self.path.clear()
            self.special_case = False
            return
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.mark_picked_up(self._tick())
            self._record(EVENT_ARRIVED, order.id)
            self._set_route(order.cus_center)
        elif self.state == STATE_DELIVERING:
            order.complete(self._tick())
            self._record(EVENT_DELIVERED, order.id)
            self.orders.pop(0)
            fee = config.SETTINGS["delivery_fee"]
            globalvar.set_value("funds", globalvar.get_value("funds", 0) + fee)
            self.state = STATE_IDLE
            self.path.clear()
            self.special_case = False
            self.wait_ticks = 0
            logger.info("Order #%s delivered by rider #%s.", order.id, self.rider_id)

    def _next_point(self, target):
        """Return the position reached in one step towards ``target``.

        Args:
            target: Waypoint ``(x, y)`` the rider is heading to.
        """
        x, y = self.pos()
        tx, ty = target
        if x != tx:
            step = min(self.speed, abs(tx - x))
            return (x + step if tx > x else x - step), y
        if y != ty:
            step = min(self.speed, abs(ty - y))
            return x, (y + step if ty > y else y - step)
        return x, y

    def _is_blocked(self):
        """Return True when the next step would enter another rider's cell."""
        if not self.path:
            return False
        nxt = self._next_point(self.path[0])
        return nxt != self.pos() and nxt in self._other_positions()

    def _advance(self):
        """Move up to ``speed`` units along the current route."""
        remaining = self.speed
        while remaining > 0 and self.path:
            tx, ty = self.path[0]
            if self.x == tx and self.y == ty:
                self.path.popleft()
                continue
            if self.x != tx:
                step = min(remaining, abs(tx - self.x))
                self.x += step if tx > self.x else -step
            else:
                step = min(remaining, abs(ty - self.y))
                self.y += step if ty > self.y else -step
            remaining -= step
            if self.x == tx and self.y == ty:
                self.path.popleft()
