"""Rider model: state machine, movement and delivery event logging.

Rider states:
    0 = idle, 1 = picking up (en route to restaurant),
    2 = delivering (en route to customer).

Transitions happen inside :meth:`Rider.move`:
    idle -> picking up   when an order is found in ``orders``
    picking up -> delivering  on arrival at the restaurant
    delivering -> idle   on delivery to the customer
"""

import logging

import globalvar
import config
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

_PLANNER = PathPlanner()


def _sign(value):
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class Rider:
    """A delivery rider.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Units travelled per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned, not yet completed orders (first is active).
        special_case: True while following a straight, single-segment route.
        waypoints: Remaining route points.
        log: List of event dicts with keys "event" and "order_id" (plus
            "time", "x", "y", "state", "rider_id").
        total_distance: Lifetime distance travelled.
    """

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider in the idle state.

        Args:
            rider_id: Unique integer identifier.
            x: Optional start x (defaults to the initial position).
            y: Optional start y.
            speed: Optional speed (defaults to DEFAULT_RIDER_SPEED).
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise ValueError("rider_id must be an integer")
        start_x, start_y = config.INITIAL_POSITION
        self.rider_id = rider_id
        self.x = start_x if x is None else x
        self.y = start_y if y is None else y
        self.speed = config.DEFAULT_RIDER_SPEED if speed is None else int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.waypoints = []
        self.log = []
        self.total_distance = 0
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Helpers
    # ------------------------------------------------------------------ #
    @property
    def state_name(self):
        """Human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _now(self):
        """Return the current simulation tick."""
        return globalvar.get_value("current_time") or 0

    def _record(self, event, order_id):
        """Append an event entry to the rider log."""
        entry = {
            "time": self._now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %s event=%s order=%s", self.rider_id, event, order_id)

    def _set_route(self, points):
        """Replace the remaining route and update the special-case flag."""
        self.waypoints = list(points)
        self.special_case = len(self.waypoints) == 1

    def _begin_pickup(self, order):
        """Transition idle -> picking up for ``order``."""
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._record("accepted_order", order.id)
        self._set_route(_PLANNER.plan((self.x, self.y),
                                      (order.restaurant_x, order.restaurant_y)))

    def _arrive_at_merchant(self, order):
        """Transition picking up -> delivering on reaching the restaurant."""
        self.state = STATE_DELIVERING
        order.status = "delivering"
        self._record("arrived_at_merchant", order.id)
        self._set_route(_PLANNER.plan((self.x, self.y),
                                      (order.customer_x, order.customer_y)))

    def _deliver(self, order):
        """Complete the active order and return to idle."""
        now = self._now()
        self._record("delivered_to_customer", order.id)
        order.complete(now)
        funds = globalvar.get_value("funds") or 0
        globalvar.set_value("funds", funds + config.DELIVERY_FEE)
        self.orders.pop(0)
        self.state = STATE_IDLE
        self.waypoints = []
        self.special_case = False

    def _travel(self, order, distance):
        """Record travelled distance for the rider and the active order."""
        self.total_distance += distance
        order.add_distance(distance)

    # ------------------------------------------------------------------ #
    # Public API
    # ------------------------------------------------------------------ #
    def move(self):
        """Advance the rider by one tick.

        Moves up to ``speed`` units along the planned route, performing state
        transitions and logging events when waypoints are reached.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                self.state = STATE_IDLE
                self.waypoints = []
                self.special_case = False
            return

        if self.state == STATE_IDLE:
            self._begin_pickup(self.orders[0])

        budget = self.speed
        while True:
            order = self.orders[0]
            if not self.waypoints:
                if self.state == STATE_PICKING_UP:
                    self._arrive_at_merchant(order)
                    continue
                if self.state == STATE_DELIVERING:
                    self._deliver(order)
                    if not self.orders:
                        return
                    self._begin_pickup(self.orders[0])
                    continue
                return
            if budget <= 0:
                return
            target_x, target_y = self.waypoints[0]
            dx = target_x - self.x
            dy = target_y - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = target_x, target_y
                budget -= dist
                self._travel(order, dist)
                self.waypoints.pop(0)
            else:
                # Routes are axis-aligned, so exactly one delta is non-zero.
                if dx:
                    self.x += _sign(dx) * budget
                else:
                    self.y += _sign(dy) * budget
                self._travel(order, budget)
                budget = 0

    def describe(self):
        """Return a dict snapshot of the rider for display/persistence."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "total_distance": self.total_distance,
        }
