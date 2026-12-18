"""Rider model: state machine, movement, and event logging."""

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

DEFAULT_SPEED = 20

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


class Rider:
    """A delivery rider that moves along the street grid.

    Each call to ``move()`` advances the rider's clock by one tick.

    State transitions:
        Idle (0) -> Picking up (1) when an order is accepted.
        Picking up (1) -> Delivering (2) on arrival at the restaurant.
        Delivering (2) -> Idle (0) on delivery to the customer.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in units (0-800).
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first entry is the active order.
        special_case: True while moving in a straight line toward a target
            that shares its row or column with the rider.
        log: List of event dictionaries with keys "time", "rider_id",
            "event", "order_id", "x", and "y".
        clock: The rider's current tick count.
        path: Remaining waypoints of the current route.
        distance_travelled: Units travelled for the active order.
    """

    def __init__(self, rider_id, speed=DEFAULT_SPEED):
        """Create a rider at the origin of the map.

        Args:
            rider_id: Unique identifier for the rider.
            speed: Movement speed in units per tick.
        """
        self.rider_id = int(rider_id)
        self.x = 0
        self.y = 0
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.clock = int(globalvar.get_value("current_tick", 0) or 0)
        self.path = []
        self.distance_travelled = 0
        self.planner = PathPlanner()
        self._record(EVENT_SPAWN, None)

    @property
    def position(self):
        """Return the current position as ``(x, y)``."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        entry = {
            "time": self.clock,
            "rider_id": self.rider_id,
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
        }
        self.log.append(entry)
        logger.debug("Rider #%d %s order=%s", self.rider_id, event, order_id)

    def _plan_to(self, target):
        """Compute a new route to ``target`` and update the special-case flag."""
        self.path = self.planner.plan(self.position, target)
        self.special_case = self.x == target[0] or self.y == target[1]

    def _accept_order(self, order):
        """Start the pickup phase for ``order``."""
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self.distance_travelled = 0
        self._plan_to(order.restaurant_pos)
        self._record(EVENT_ACCEPTED, order.id)

    def _arrive_at_merchant(self, order):
        """Handle arrival at the restaurant and start the delivery phase."""
        self._record(EVENT_ARRIVED, order.id)
        self.state = STATE_DELIVERING
        order.status = "delivering"
        self._plan_to(order.customer_pos)

    def _deliver(self, order):
        """Handle delivery to the customer and release the rider."""
        self._record(EVENT_DELIVERED, order.id)
        order.complete(self.clock, self.distance_travelled)
        self.orders.pop(0)
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False
        self.distance_travelled = 0
        logger.info("Order #%d delivered by rider #%d", order.id, self.rider_id)

    def _step_towards(self, target, budget):
        """Move toward the next waypoint using at most ``budget`` units.

        Returns:
            The unused movement budget.
        """
        tx, ty = target
        if (self.x, self.y) == (tx, ty):
            self.path.pop(0)
            return budget

        used = 0
        dx = tx - self.x
        if dx != 0 and budget > 0:
            step = min(budget, abs(dx))
            self.x += step if dx > 0 else -step
            budget -= step
            used += step

        dy = ty - self.y
        if dy != 0 and budget > 0:
            step = min(budget, abs(dy))
            self.y += step if dy > 0 else -step
            budget -= step
            used += step

        self.distance_travelled += used
        if (self.x, self.y) == (tx, ty):
            self.path.pop(0)
        return budget

    def move(self):
        """Advance the rider by one tick.

        Increments the rider's clock, accepts the first queued order if the
        rider is idle, moves along the route, and triggers the arrival and
        delivery transitions when the route ends.
        """
        self.clock += 1

        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._accept_order(self.orders[0])

        budget = self.speed
        while budget > 0:
            if self.path:
                budget = self._step_towards(self.path[0], budget)
                continue
            if not self.orders:
                self.state = STATE_IDLE
                break
            order = self.orders[0]
            if self.state == STATE_PICKING_UP:
                self._arrive_at_merchant(order)
            else:
                self._deliver(order)
                break

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
        }
