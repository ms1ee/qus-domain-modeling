"""Rider model: movement, state machine, and event logging.

State machine:
    IDLE (0)  -> PICKING_UP (1) when an order is accepted
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant
    DELIVERING (2) -> IDLE (0) on delivery (or PICKING_UP for the next queued order)
"""

import logging

import globalvar
from pathplanner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {STATE_IDLE: "idle", STATE_PICKING_UP: "picking up", STATE_DELIVERING: "delivering"}

INITIAL_X = 435
INITIAL_Y = 385
DEFAULT_SPEED = 10
MAX_WAIT_TICKS = 3
DELIVERY_FEE = 100
_MAX_RESOLVE_STEPS = 20
_MAP_MAX = 800


class Rider:
    """A delivery rider that moves along streets and serves assigned orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current coordinates (0-800).
        speed: Movement in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True while yielding/forcing past a blocked intersection.
        path: Remaining points on the current route.
        target: Current destination (restaurant or customer location).
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id):
        """Create an idle rider at the initial location (435, 385) with speed 10.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = rider_id
        self.x = INITIAL_X
        self.y = INITIAL_Y
        self.speed = DEFAULT_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.target = None
        self.wait_ticks = 0
        self.completed_count = 0
        self.log = []
        self._record("spawn", None)

    def position(self):
        """Return the current (x, y) position as a tuple."""
        return (self.x, self.y)

    def move(self):
        """Advance the rider by one tick.

        Handles state transitions, arrival events, log entries and movement
        along the street network.
        """
        if not self.orders:
            self._become_idle()
            return
        if self.state == STATE_IDLE:
            self._begin_order()
        self._resolve_arrivals()
        if self.path:
            self._advance()
            self._resolve_arrivals()

    def _resolve_arrivals(self):
        """Compute routes and process arrivals until the rider is en route."""
        steps = 0
        while self.orders and not self.path and steps < _MAX_RESOLVE_STEPS:
            steps += 1
            if self.position() == self.target:
                self._on_arrival()
            else:
                self.path = self._plan_route(self.target)
                if not self.path:
                    logger.error("rider %s found no route to %s", self.rider_id, self.target)
                    break

    def _plan_route(self, goal):
        """Plan the point sequence from the current position to ``goal``.

        A rider that is off the street network first drives to the nearest
        street point, then follows the grid route.

        Args:
            goal: Destination intersection.

        Returns:
            List of points to visit in order (excluding the current position).
        """
        if PathPlanner.is_on_street(self.position()):
            return PathPlanner.route_from(self.position(), goal)
        entry = self._nearest_street_point()
        return [entry] + PathPlanner.route_from(entry, goal)

    def _nearest_street_point(self):
        """Return the closest point on a street to the rider's position."""
        x, y = self.position()
        near_y = min(max(((y + 50) // 100) * 100, 0), _MAP_MAX)
        near_x = min(max(((x + 50) // 100) * 100, 0), _MAP_MAX)
        horizontal_candidate = (x, near_y)
        vertical_candidate = (near_x, y)
        if abs(y - near_y) <= abs(x - near_x):
            return horizontal_candidate
        return vertical_candidate

    def _begin_order(self):
        """Accept the first queued order and start driving to the restaurant."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        self.target = order.res_pos
        self.path = []
        order.status = "picking_up"
        self._record("accepted_order", order.id)

    def _on_arrival(self):
        """Handle arriving at the current target (restaurant or customer)."""
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            self.target = order.cus_pos
            self.path = []
            order.status = "delivering"
            self._record("arrived_at_merchant", order.id)
            return

        tick = globalvar.get_value("tick", 0)
        order.complete(tick)
        self.orders.pop(0)
        self.completed_count += 1
        self.path = []
        self.target = None
        funds = globalvar.get_value("funds", 0)
        globalvar.set_value("funds", funds + DELIVERY_FEE)
        self._record("delivered_to_customer", order.id)
        if self.orders:
            self._begin_order()
        else:
            self._become_idle()

    def _become_idle(self):
        """Return to the idle state and release the rider's route."""
        self.state = STATE_IDLE
        self.target = None
        self.path = []
        self.special_case = False
        self.wait_ticks = 0

    def _advance(self):
        """Move up to ``speed`` units toward the next point on the path.

        Movement is axis-aligned. If the next intersection is occupied by an
        idle rider, the rider waits up to MAX_WAIT_TICKS ticks and then passes
        through to avoid deadlock.
        """
        nxt = self.path[0]
        riders = globalvar.get_value("riders", [])
        blocked = PathPlanner.is_blocked(nxt, self, riders)
        if blocked and self.wait_ticks < MAX_WAIT_TICKS:
            self.wait_ticks += 1
            self.special_case = True
            return
        self.wait_ticks = 0
        self.special_case = blocked

        dx = nxt[0] - self.x
        dy = nxt[1] - self.y
        dist = abs(dx) + abs(dy)
        if dist <= self.speed:
            self.x, self.y = nxt
            self.path.pop(0)
        elif dx:
            self.x += self.speed if dx > 0 else -self.speed
        else:
            self.y += self.speed if dy > 0 else -self.speed

    def _record(self, event, order_id):
        """Append a status-change entry to the rider's log.

        Args:
            event: One of "spawn", "accepted_order", "arrived_at_merchant",
                "delivered_to_customer".
            order_id: Related order ID, or None.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": globalvar.get_value("tick", 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "completed_count": self.completed_count,
            "log": list(self.log),
        }
