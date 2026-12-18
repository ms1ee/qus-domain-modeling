"""Rider model: state machine, grid movement and event log.

Rider state transitions:
    IDLE (0) -> PICKING_UP (1) when an order is present in ``orders``.
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant.
    DELIVERING (2) -> IDLE (0) (or PICKING_UP for the next order)
        on delivery to the customer.
"""

import logging

from globalvar import get_value
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

DEFAULT_SPEED = 10
SPAWN_POSITION = (0, 0)  # grid origin


def _now():
    """Return the current simulated time published by the system."""
    return get_value("current_time", 0)


class Rider:
    """A delivery rider that moves on the grid and serves orders."""

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2
    STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

    def __init__(self, rider_id, speed=DEFAULT_SPEED):
        """Create a rider at the spawn point in the idle state.

        Args:
            rider_id: Unique integer identifier.
            speed: Movement speed in units per tick (must be positive).

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        speed = int(speed)
        if speed <= 0:
            raise ValueError("Rider speed must be a positive integer")
        self.rider_id = int(rider_id)
        self.x, self.y = SPAWN_POSITION
        self.speed = speed
        self.state = self.IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.waypoints = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current position as ``(x, y)``."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Return a human readable name of the current state."""
        return self.STATE_NAMES.get(self.state, "unknown")

    def move(self):
        """Advance the rider by one tick.

        The rider always uses up to ``speed`` units of movement this tick,
        including leftover movement after reaching a restaurant or customer.
        Order acceptance (idle -> picking up), arrival at the restaurant and
        delivery at the customer are handled along the way.
        """
        budget = self.speed
        if self.state == self.IDLE:
            if not self.orders:
                return
            self._accept(self.orders[0])
        while self.state != self.IDLE:
            budget = self._advance(budget)
            if self.waypoints:
                break
            self._on_arrival()

    def _accept(self, order):
        """Start the pickup phase for ``order``."""
        self.state = self.PICKING_UP
        order.status = order.PICKING_UP
        self._set_target(order.restaurant_pos)
        self._record("accepted_order", order.id)

    def _set_target(self, target):
        """Plan a route from the current position to ``target``."""
        route = self._planner.plan(self.position, target, self.speed)
        self.waypoints = list(route.waypoints)
        self.special_case = route.straight

    def _advance(self, budget):
        """Move along the waypoints using at most ``budget`` units.

        Returns:
            The movement budget left unused after this call.
        """
        remaining = budget
        while remaining > 0 and self.waypoints:
            tx, ty = self.waypoints[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                self.waypoints.pop(0)
                continue
            if dist <= remaining:
                self.x, self.y = tx, ty
                self.waypoints.pop(0)
                remaining -= dist
                continue
            # Partial movement along the current axis-aligned segment.
            if dx:
                step = min(abs(dx), remaining)
                self.x += step if dx > 0 else -step
                remaining -= step
            if remaining > 0 and dy:
                step = min(abs(dy), remaining)
                self.y += step if dy > 0 else -step
                remaining -= step
            break
        return remaining

    def _on_arrival(self):
        """Handle reaching the current waypoint target."""
        if not self.orders:
            self._become_idle()
            return
        order = self.orders[0]
        if self.state == self.PICKING_UP:
            self.state = self.DELIVERING
            order.status = order.DELIVERING
            self._record("arrived_at_merchant", order.id)
            self._set_target(order.customer_pos)
        else:
            order.complete(_now())
            self._record("delivered_to_customer", order.id)
            self.orders.pop(0)
            if self.orders:
                self._accept(self.orders[0])
            else:
                self._become_idle()

    def _become_idle(self):
        """Return to the idle state with no active route."""
        self.state = self.IDLE
        self.waypoints = []
        self.special_case = False

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        entry = {
            "time": _now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s order=%s", self.rider_id, event, order_id)

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "log": list(self.log),
        }
