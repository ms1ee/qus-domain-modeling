"""Rider model: state machine, street-based movement, and event logging.

A rider is idle (0) until an order is appended to ``orders``. The next call
to ``move()`` accepts the order (idle -> picking up), drives to the
restaurant (picking up -> delivering) and then to the customer (delivering
-> idle). Each transition is recorded in ``log``.
"""

import logging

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

MAX_LOG_ENTRIES = 1000
DEFAULT_SPEED = 20
DEFAULT_START = 400


def _current_tick():
    """Return the simulated clock value stored in globalvar."""
    return int(globalvar.get_value("tick", 0) or 0)


class Rider:
    """A delivery rider that moves along the street grid."""

    def __init__(self, rider_id, speed=None, x=None, y=None):
        """Create a rider in the idle state and log its spawn.

        Args:
            rider_id: Unique integer identifier.
            speed: Movement speed in units per tick (default from config).
            x: Initial x coordinate (default from config start point).
            y: Initial y coordinate (default from config start point).

        Raises:
            ValueError: If the speed is not positive.
        """
        config = globalvar.get_value("config") or {}
        self.rider_id = int(rider_id)
        self.x = int(config.get("start_x", DEFAULT_START) if x is None else x)
        self.y = int(config.get("start_y", DEFAULT_START) if y is None else y)
        self.speed = int(
            config.get("rider_speed", DEFAULT_SPEED) if speed is None else speed
        )
        if self.speed <= 0:
            raise ValueError("Rider speed must be positive")
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.log = []
        self.total_distance = 0
        self.planner = PathPlanner(
            turn_penalty=config.get("turn_penalty", 10))
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current ``(x, y)`` position."""
        return self.x, self.y

    def active_order(self):
        """Return the order currently being served, or None."""
        return self.orders[0] if self.orders else None

    def move(self):
        """Advance the rider by one tick.

        Handles order acceptance, movement along the planned route and the
        state transitions on arrival at the restaurant and the customer.

        Returns:
            List of ``(event_name, order)`` tuples that happened this tick.
        """
        events = []
        tick = _current_tick()
        order = self.active_order()

        if self.state == STATE_IDLE and order is not None:
            self.state = STATE_PICKING_UP
            order.mark_accepted(tick)
            self.route = self.planner.plan_route(self.position, order.res_pos)
            events.append(self._record("accepted_order", order))

        if self.state == STATE_IDLE:
            return events

        if order is None:
            logger.warning("Rider #%d in state %d without order; resetting.",
                           self.rider_id, self.state)
            self._reset_to_idle()
            return events

        self._advance(order)
        if self.route:
            return events

        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.mark_picked_up(tick)
            self.route = self.planner.plan_route(self.position, order.cus_pos)
            events.append(self._record("arrived_at_merchant", order))
        elif self.state == STATE_DELIVERING:
            order.complete(tick)
            self.orders.pop(0)
            self.state = STATE_IDLE
            self.route = []
            events.append(self._record("delivered_to_customer", order))
        return events

    def _advance(self, order):
        """Move along the current route using up to ``speed`` units.

        Each leg is axis-aligned, so the rider moves along one coordinate
        at a time. Reached waypoints are removed from the route.

        Args:
            order: The active order; its travel distance is updated.
        """
        budget = self.speed
        moved = 0
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            if self.x == tx and self.y == ty:
                self.route.pop(0)
                continue
            if self.x != tx:
                step = min(budget, abs(tx - self.x))
                sign = 1 if tx > self.x else -1
                self.x += sign * step
            else:
                step = min(budget, abs(ty - self.y))
                sign = 1 if ty > self.y else -1
                self.y += sign * step
            budget -= step
            moved += step
            if self.x == tx and self.y == ty:
                self.route.pop(0)

        if moved:
            order.travel_distance += moved
            self.total_distance += moved
        self.special_case = not PathPlanner.is_on_street(self.x, self.y)

    def _reset_to_idle(self):
        """Return the rider to a clean idle state after an inconsistency."""
        self.state = STATE_IDLE
        self.route = []
        self.special_case = False

    def _record(self, event, order):
        """Append a log entry and return the event tuple.

        Args:
            event: Event name such as ``"accepted_order"``.
            order: Related Order object, or None.

        Returns:
            Tuple ``(event, order)``.
        """
        entry = {
            "event": event,
            "order_id": order.id if order is not None else None,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "rider_id": self.rider_id,
        }
        self.log.append(entry)
        overflow = len(self.log) - MAX_LOG_ENTRIES
        if overflow > 0:
            del self.log[:overflow]
        return event, order
