"""Rider model: state machine, street-based movement and order handling.

State transitions:
    Idle (0) -> Picking Up (1) when an order is accepted.
    Picking Up (1) -> Delivering (2) on arrival at the restaurant.
    Delivering (2) -> Idle (0) on delivery to the customer.

Riders move only along the planned street route. Riders do not block one
another, so deadlock is impossible: every tick each rider advances
unconditionally along its own waypoint list.
"""

import logging

import globalvar
from config import setting
from grid import spawn_point
from path_planner import PathPlanner

LOGGER = logging.getLogger("dispatch")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
MAX_LOG_ENTRIES = 5000


def _current_tick():
    """Return the current simulation tick from the global store."""
    return int(globalvar.get_value("current_tick", 0))


class Rider:
    """A delivery rider that moves on the grid and fulfils orders.

    Attributes:
        rider_id: Unique positive integer identifier.
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: List of assigned orders; the first one is the active order.
        special_case: True while the current route targets a point directly above/below.
        log: List of event dictionaries with keys ``event`` and ``order_id``.
        distance_travelled: Total distance moved in map units.
    """

    def __init__(self, rider_id):
        """Create a rider on a road.

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = spawn_point(self.rider_id)
        self.speed = int(setting("rider_speed"))
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.distance_travelled = 0
        self._planner = PathPlanner(speed=self.speed)
        self._route = []
        self._record("spawn", None)

    @property
    def position(self):
        """Current position as a tuple ``(x, y)``."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self):
        """Advance the rider by one tick, applying state transitions as needed."""
        if self.state != IDLE and not self.orders:
            LOGGER.warning("Rider %d was %s without orders; resetting.",
                           self.rider_id, self.state_name)
            self.reset_to_idle()
            return
        if self.state == IDLE:
            if not self.orders:
                return
            self._accept_order(self.orders[0])
        if self.state == PICKING_UP:
            if self._advance():
                self._arrive_at_merchant()
        elif self.state == DELIVERING:
            if self._advance():
                self._deliver_order()

    def reset_to_idle(self):
        """Force the rider back to the idle state and clear the active route."""
        self.state = IDLE
        self._route = []
        self.special_case = False

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "distance_travelled": self.distance_travelled,
        }

    def _accept_order(self, order):
        """Start the pickup phase for the given order."""
        self.state = PICKING_UP
        order.set_status("picking_up")
        self._record("accepted_order", order.id)
        self._set_route(order.restaurant_pos)

    def _arrive_at_merchant(self):
        """Handle arrival at the restaurant and start the delivery phase."""
        order = self.orders[0]
        self.state = DELIVERING
        order.set_status("delivering")
        self._record("arrived_at_merchant", order.id)
        self._set_route(order.customer_pos)

    def _deliver_order(self):
        """Complete the active order and return the rider to idle."""
        order = self.orders.pop(0)
        order.complete(_current_tick())
        self._record("delivered_to_customer", order.id)
        self.reset_to_idle()

    def _set_route(self, goal):
        """Plan a street route from the current position to ``goal``."""
        route = self._planner.plan(self.position, goal)
        self._route = list(route.waypoints)
        self.special_case = route.special_case

    def _advance(self):
        """Move up to ``speed`` units along the current route.

        Returns:
            True when the route is exhausted (the rider has arrived).
        """
        budget = self.speed
        while budget > 0 and self._route:
            target_x, target_y = self._route[0]
            dx = target_x - self.x
            dy = target_y - self.y
            if dx == 0 and dy == 0:
                self._route.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            self.distance_travelled += step
            if (self.x, self.y) == (target_x, target_y):
                self._route.pop(0)
        return not self._route

    def _record(self, event, order_id):
        """Append an event entry to the rider log, bounding its size."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        overflow = len(self.log) - MAX_LOG_ENTRIES
        if overflow > 0:
            del self.log[:overflow]
