"""Rider entity: state machine, grid movement, and event logging.

State machine:
    IDLE (0)        -> PICKING_UP (1) when an order is assigned
    PICKING_UP (1)  -> DELIVERING (2) on arrival at the restaurant
    DELIVERING (2)  -> IDLE (0) on delivery (or PICKING_UP for the next order)
"""

import logging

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

LABEL_MERCHANT = "merchant"
LABEL_CUSTOMER = "customer"

MAX_WAIT_TICKS = 3
DEFAULT_SPAWN_X = 400
DEFAULT_SPAWN_Y = 400

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves on the grid and serves assigned orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current integer position.
        speed: Units moved per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True while on a straight-line route or waiting for a conflict.
        route: Remaining waypoints as ``(x, y, label)`` tuples.
        total_distance: Cumulative distance travelled in units.
        log: List of event dictionaries with keys ``event``, ``order_id``,
            ``time``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id, x=DEFAULT_SPAWN_X, y=DEFAULT_SPAWN_Y, speed=None):
        """Create an idle rider and record its spawn event.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (defaults to the map centre, 400).
            y: Initial y coordinate (defaults to the map centre, 400).
            speed: Units per tick; defaults to the configured rider speed (100).
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed) if speed is not None else int(
            config.PARAMS["default_rider_speed"])
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.total_distance = 0
        self.wait_ticks = 0
        self.log = []
        self._record(EVENT_SPAWN, None)

    @property
    def position(self):
        """Current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def state_name(self):
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self):
        """Return the active order or None."""
        return self.orders[0] if self.orders else None

    def move(self):
        """Advance the rider by one tick.

        Handles idle-to-picking-up activation, route planning, movement along
        the route, arrival events and order completion.
        """
        if not self.orders:
            self.route = []
            self.special_case = False
            self.wait_ticks = 0
            if self.state != STATE_IDLE:
                self._set_state(STATE_IDLE)
            return
        if self.state == STATE_IDLE:
            self.begin_pickup()
        elif not self.route:
            self._plan_route()
        self._travel()

    def begin_pickup(self):
        """Activate the first queued order: enter PICKING_UP and plan the route."""
        if not self.orders:
            return
        order = self.orders[0]
        self._set_state(STATE_PICKING_UP)
        order.mark_picking_up()
        self._record(EVENT_ACCEPTED, order.id)
        self._plan_route()

    def _travel(self):
        """Spend this tick's movement budget along the planned route."""
        budget = self.speed
        while budget > 0 and self.route:
            tx, ty, label = self.route[0]
            if (self.x, self.y) != (tx, ty):
                if self._is_blocked(tx, ty) and self.wait_ticks < MAX_WAIT_TICKS:
                    # Yield to a moving rider occupying the next waypoint.
                    self.wait_ticks += 1
                    self.special_case = True
                    return
                self.wait_ticks = 0
                budget -= self._step_towards(tx, ty, budget)
            if (self.x, self.y) == (tx, ty):
                self.route.pop(0)
                if label is not None:
                    self._handle_stop(label)

    def _step_towards(self, tx, ty, budget):
        """Move up to ``budget`` units along the current axis-aligned leg.

        Returns:
            The number of units actually moved.
        """
        moved = 0
        if self.x != tx:
            step = min(budget, abs(tx - self.x))
            self.x += step if tx > self.x else -step
            moved = step
        elif self.y != ty:
            step = min(budget, abs(ty - self.y))
            self.y += step if ty > self.y else -step
            moved = step
        self.total_distance += moved
        return moved

    def _handle_stop(self, label):
        """React to reaching a restaurant or customer stop."""
        if not self.orders:
            return
        order = self.orders[0]
        if label == LABEL_MERCHANT:
            self._set_state(STATE_DELIVERING)
            order.mark_delivering()
            self._record(EVENT_ARRIVED, order.id)
        elif label == LABEL_CUSTOMER:
            finished = self.orders.pop(0)
            finished.complete(self._now())
            self._record(EVENT_DELIVERED, finished.id)
            self.route = []
            self.special_case = False
            if self.orders:
                self.begin_pickup()
            else:
                self._set_state(STATE_IDLE)

    def _plan_route(self):
        """Plan the route for the active order from the current position."""
        if not self.orders:
            self.route = []
            return
        order = self.orders[0]
        stops = []
        if self.state == STATE_PICKING_UP:
            stops.append((order.restaurant_pos, LABEL_MERCHANT))
        stops.append((order.customer_pos, LABEL_CUSTOMER))
        route = _PLANNER.plan_route(
            (self.x, self.y), stops, self._occupied_positions(), self.speed)
        self.route = list(route.waypoints)
        self.special_case = route.special_case

    def _is_blocked(self, tx, ty):
        """True if a different moving rider sits on the target waypoint."""
        for other in self._other_riders():
            if other.route and (other.x, other.y) == (tx, ty):
                return True
        return False

    def _occupied_positions(self):
        """Positions of all other riders."""
        return {(other.x, other.y) for other in self._other_riders()}

    def _other_riders(self):
        """All riders except this one."""
        riders = globalvar.get_value("riders", []) or []
        return [other for other in riders if other is not self]

    def _set_state(self, new_state):
        """Assign a new state value."""
        self.state = new_state

    def _now(self):
        """Current simulated tick."""
        return int(globalvar.get_value("simulated_time", 0))

    def _record(self, event, order_id):
        """Append an event record to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("t=%d rider=%d event=%s order=%s pos=(%d,%d)",
                    entry["time"], self.rider_id, event, order_id, self.x, self.y)
        return entry
