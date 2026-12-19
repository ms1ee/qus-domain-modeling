"""Rider model: state machine, street-based movement and event logging.

State machine:
    IDLE (0)        -> PICKING_UP (1)  when an order is accepted,
    PICKING_UP (1)  -> DELIVERING (2)  on arrival at the restaurant,
    DELIVERING (2)  -> IDLE (0)        on delivery to the customer.

Riders move at most ``speed`` units per tick along planned routes. A rider
waits when the next waypoint is occupied by a moving rider with a lower ID.
Because waiting only follows strictly decreasing IDs, this cannot deadlock.
"""

import logging

import config
import globalvar
from grid import Grid
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

_GRID = Grid()

# Riders start at points where neither coordinate is an integer hundred
# (cell-center lattice points). These are not the integer-hundred points
# that the PRD reserves for restaurant and customer locations, and they lie
# on the planner lattice so routes start cleanly from them.
_SPAWN_POINTS = [
    (x * 100 + 50, y * 100 + 50)
    for x in range(_GRID.width)
    for y in range(_GRID.height)
]


def _current_tick():
    """Return the simulated clock value stored in the global variables."""
    return int(globalvar.get_value("current_tick", 0) or 0)


def _sign(value):
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class Rider:
    """A delivery rider that moves on the map and serves orders."""

    def __init__(self, rider_id):
        """Create an idle rider placed on a valid starting point.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = int(rider_id)
        spawn_x, spawn_y = _SPAWN_POINTS[(self.rider_id - 1) % len(_SPAWN_POINTS)]
        self.x = spawn_x
        self.y = spawn_y
        self.speed = int(config.SETTINGS["rider_speed"])
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.path = []
        self._planner = PathPlanner(_GRID)
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current (x, y) position."""
        return (self.x, self.y)

    def state_name(self):
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self):
        """Return the order being served, or None when the list is empty."""
        return self.orders[0] if self.orders else None

    def move(self):
        """Advance the rider by one tick.

        Handles order acceptance, movement toward the current target, arrival
        at the restaurant (pickup) and arrival at the customer (delivery).
        """
        order = self.current_order()
        if order is None:
            if self.state != IDLE:
                self.recover()
            return

        if self.state == IDLE:
            self.state = PICKING_UP
            order.status = "picking_up"
            self._record("accepted_order", order.id)
            self._plan_to(order.res_pos)

        target = order.res_pos if self.state == PICKING_UP else order.cus_pos

        if not self.path and self.position != target:
            self._plan_to(target)
        if self.position == target and not self.path:
            self._arrive(order)
            return

        waiting = self._next_blocked()
        self.special_case = waiting or (self.x == target[0] and self.y != target[1])
        if waiting:
            return

        self._advance()
        if self.position == target and not self.path:
            self._arrive(order)

    def recover(self):
        """Reset movement state after an error, keeping assigned orders."""
        self.state = IDLE
        self.path = []
        self.special_case = False

    def to_dict(self):
        """Return a JSON-serializable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
        }

    def _plan_to(self, goal):
        """Compute a route from the current position to ``goal``."""
        self.path = self._planner.plan(self.position, goal)
        if not self.path and self.position != goal:
            logger.warning("Rider %s found no route; jumping to target", self.rider_id)
            self.path = [goal]

    def _next_blocked(self):
        """Return True if the next waypoint is held by a moving lower-ID rider."""
        if not self.path:
            return False
        next_point = self.path[0]
        for other in globalvar.get_value("riders") or []:
            if other is self or other.state == IDLE:
                continue
            if other.rider_id < self.rider_id and other.position == next_point:
                return True
        return False

    def _advance(self):
        """Move along the path by at most ``speed`` units."""
        budget = self.speed
        while budget > 0 and self.path:
            next_x, next_y = self.path[0]
            dx = next_x - self.x
            dy = next_y - self.y
            distance = abs(dx) + abs(dy)
            step = min(budget, distance)
            self.x += _sign(dx) * step
            self.y += _sign(dy) * step
            budget -= step
            if step == distance:
                self.path.pop(0)

    def _arrive(self, order):
        """Handle arrival at the current target and advance the state machine."""
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.status = "delivering"
            self._record("arrived_at_merchant", order.id)
            self._plan_to(order.cus_pos)
        elif self.state == DELIVERING:
            if order in self.orders:
                self.orders.remove(order)
            order.complete(_current_tick())
            self.state = IDLE
            self.path = []
            self.special_case = False
            self._record("delivered_to_customer", order.id)

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def __repr__(self):
        return f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), state={self.state_name()})"
