"""Rider model: state machine, street-based movement and event logging.

Riders move along streets (grid lines) at ``speed`` map units per tick.
Each rider serves its order queue in order. For every order it runs the cycle
Idle -> Picking Up -> Delivering -> Idle. A leg ends exactly at the restaurant
or customer location, approached from the serving street intersection.

Riders do not physically block one another. An order is always served by
exactly one rider, and a rider never skips a queued order. Route planning is
deterministic, which avoids oscillation between riders.
"""

import logging
import random

import config
import globalvar
from grid import CELL_SIZE, PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking_up", DELIVERING: "delivering"}

# Reasonable fixed movement speed in map units per tick. A street segment of
# one cell (100 units) is covered in exactly 10 ticks.
DEFAULT_RIDER_SPEED = 10

# Offset of spawn points inside a cell. Points at integer hundreds are
# restaurant/customer positions, cell centers sit at +50, so +25 is a road
# point that is neither.
SPAWN_OFFSET = 25

_planner = PathPlanner()


def _now():
    """Return the current simulated tick."""
    value = globalvar.get_value("current_tick")
    return value if isinstance(value, int) else 0


def _spawn_point():
    """Return a random initial road point inside the map.

    Per the PRD, points at integer hundreds are restaurant/customer locations
    and other points are roads. The spawn point has neither coordinate at an
    integer hundred and is not a cell center, so it is a road point. Its
    nearest street intersection is reached on the first leg.
    """
    cells = range(0, 8)
    return (random.choice(cells) * CELL_SIZE + SPAWN_OFFSET,
            random.choice(cells) * CELL_SIZE + SPAWN_OFFSET)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current x coordinate.
        y (int): Current y coordinate.
        speed (int): Movement speed in map units per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list): Assigned orders; index 0 is the active order.
        special_case (bool): True when the rider is already at the serving
            intersection for the current leg.
        route (list[tuple[int, int]]): Remaining waypoints for the leg.
        log (list[dict]): Status history with keys ``event``, ``order_id``,
            ``time``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id):
        """Create a rider on an initial road point.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = _spawn_point()
        self.speed = DEFAULT_RIDER_SPEED
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.log = []
        self._record("spawn", None)

    @property
    def position(self):
        """Current ``(x, y)`` position as a tuple."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _record(self, event, order_id):
        """Append a status event to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": _now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _plan(self, access, location):
        """Compute the waypoints for a leg.

        The rider travels along streets to the serving intersection
        ``access`` and then approaches ``location`` (the cell center).

        Args:
            access: Street intersection serving the location.
            location: Restaurant or customer cell center.
        """
        start = self.position
        waypoints = [p for p in _planner.path_from_point(start, access) if p != start]
        if tuple(location) != tuple(access):
            waypoints.append(tuple(location))
        self.route = waypoints
        self.special_case = start == tuple(access)

    def _accept_order(self, order):
        """Idle -> Picking Up: accept the first queued order."""
        self.state = PICKING_UP
        order.status = "picking_up"
        self._plan(order.restaurant_access, order.res_pos)
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self, order):
        """Picking Up -> Delivering: food collected, head to the customer."""
        self.state = DELIVERING
        order.status = "delivering"
        self._plan(order.customer_access, order.cus_pos)
        self._record("arrived_at_merchant", order.id)

    def _complete_delivery(self, order):
        """Delivering -> Idle: finish the order and release the rider."""
        self._record("delivered_to_customer", order.id)
        order.mark_completed(_now())
        self.orders.pop(0)
        self.state = IDLE
        self.route = []
        self.special_case = False
        fee = config.setting("delivery_fee")
        funds = globalvar.get_value("funds") or 0
        globalvar.set_value("funds", funds + fee)

    def _reset_to_idle(self):
        """Recover from an inconsistent state by returning to idle."""
        self.state = IDLE
        self.route = []
        self.special_case = False

    def _advance(self):
        """Move along the route for one tick.

        Returns:
            bool: True when the rider has reached the end of the current leg.
        """
        budget = self.speed
        while self.route and budget > 0:
            wx, wy = self.route[0]
            dx = wx - self.x
            dy = wy - self.y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                self.route.pop(0)
                continue
            if dist <= budget:
                self.x, self.y = wx, wy
                budget -= dist
                self.route.pop(0)
            else:
                if dx:
                    step = min(budget, abs(dx))
                    self.x += step if dx > 0 else -step
                    budget -= step
                if dy and budget > 0:
                    step = min(budget, abs(dy))
                    self.y += step if dy > 0 else -step
                    budget -= step
        return not self.route

    def move(self):
        """Advance the rider by one tick.

        Handles state transitions and their log entries:
        - Idle with queued order -> Picking Up (``accepted_order``); the rider
          starts moving toward the restaurant in the same tick.
        - Picking Up arriving at the restaurant -> Delivering
          (``arrived_at_merchant``).
        - Delivering arriving at the customer -> Idle
          (``delivered_to_customer``).
        """
        if self.state == IDLE:
            if not self.orders:
                return
            self._accept_order(self.orders[0])
        if not self.orders:
            logger.warning("Rider %s was active without orders; resetting",
                           self.rider_id)
            self._reset_to_idle()
            return
        order = self.orders[0]
        if not self._advance():
            return
        if self.state == PICKING_UP:
            self._arrive_at_merchant(order)
        else:
            self._complete_delivery(order)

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
        }
