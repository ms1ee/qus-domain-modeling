"""Rider entity: state machine, movement along streets and event log."""

import logging
import random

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

# Deterministic defaults for a rider created without explicit attributes.
# (50, 100) lies in the middle of a street block on the y=100 street.
DEFAULT_START_POSITION = (50, 100)
DEFAULT_SPEED = 10

MAX_BLOCKED_TICKS = 2
MAX_LOG_ENTRIES = 5000


def _current_tick():
    """Return the current simulated tick from the global store."""
    return globalvar.get_value("tick", 0)


class Rider:
    """A delivery rider who moves along streets and serves assigned orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current position on the street grid.
        speed: Distance units covered per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned Order objects; the first one is served first.
        special_case: True while moving in a straight line (same street line
            as the target, i.e. directly above/below or beside it).
        route: Remaining waypoints for the current leg.
        log: List of event dicts with keys "event" and "order_id" plus
            "tick", "rider_id", "x", "y" and "state".
    """

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider.

        Args:
            rider_id: Unique identifier.
            x, y: Optional start position on a street; a default street
                position is used when omitted.
            speed: Optional speed in units/tick; DEFAULT_SPEED when omitted.

        Raises:
            ValueError: If the start is off-road or the speed is not positive.
        """
        self.rider_id = int(rider_id)
        if x is None or y is None:
            x, y = DEFAULT_START_POSITION
        if not PathPlanner.in_bounds(x, y) or not PathPlanner.is_on_road(x, y):
            raise ValueError(f"rider start ({x}, {y}) is not on a road")
        self.x = int(x)
        self.y = int(y)
        if speed is None:
            speed = DEFAULT_SPEED
        if int(speed) <= 0:
            raise ValueError("rider speed must be positive")
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.blocked_ticks = 0
        self.log = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _record(self, event, order):
        """Append an event entry to the rider's log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order: Related Order object or None.
        """
        entry = {
            "event": event,
            "order_id": order.id if order is not None else None,
            "tick": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]
        logger.info("rider %d %s order=%s at (%d,%d)",
                    self.rider_id, event, entry["order_id"], self.x, self.y)

    def _at(self, point):
        """Return True when the rider stands exactly on ``point``."""
        return (self.x, self.y) == (point[0], point[1])

    def _occupied_positions(self):
        """Return positions of other riders that currently hold orders.

        Idle riders are not considered obstacles, so they never delay a
        rider that is actively serving an order.
        """
        riders = globalvar.get_value("riders", []) or []
        return {(r.x, r.y) for r in riders
                if r is not self and r.orders}

    def _travel(self, target):
        """Move up to ``speed`` units toward ``target`` along streets.

        If the destination of this tick is occupied by another busy rider,
        the rider waits (up to MAX_BLOCKED_TICKS ticks) to avoid collisions;
        after that it proceeds so that the simulation can never deadlock.

        Args:
            target: (x, y) destination location.
        """
        tx, ty = target
        if not self.route:
            self.route = PathPlanner.plan(self.x, self.y, tx, ty)
        self.special_case = self.x == tx or self.y == ty

        trial_route = list(self.route)
        new_x, new_y = PathPlanner.walk(self.x, self.y, trial_route, self.speed)
        if ((new_x, new_y) != (self.x, self.y)
                and (new_x, new_y) in self._occupied_positions()
                and self.blocked_ticks < MAX_BLOCKED_TICKS):
            self.blocked_ticks += 1
            logger.debug("rider %d yields at (%d,%d)", self.rider_id,
                         new_x, new_y)
            return
        self.blocked_ticks = 0
        self.x, self.y = new_x, new_y
        self.route = trial_route

    # ------------------------------------------------------------------
    # Public behaviour
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick.

        Handles all state transitions:
            idle -> picking up when an order has been assigned,
            picking up -> delivering on reaching the restaurant,
            delivering -> idle on reaching the customer.
        """
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self.state = STATE_PICKING_UP
            self.route = []
            order = self.orders[0]
            order.mark_picking_up(_current_tick())
            self._record("accepted_order", order)

        if self.state == STATE_PICKING_UP:
            order = self.orders[0]
            if self._at(order.res_pos):
                self.state = STATE_DELIVERING
                self.route = []
                order.mark_delivering(_current_tick())
                self._record("arrived_at_merchant", order)
                return
            self._travel(order.res_pos)
            return

        if self.state == STATE_DELIVERING:
            order = self.orders[0]
            if self._at(order.cus_pos):
                order.mark_completed(_current_tick())
                self.orders.pop(0)
                self.state = STATE_IDLE
                self.route = []
                self.special_case = False
                self._record("delivered_to_customer", order)
                return
            self._travel(order.cus_pos)
