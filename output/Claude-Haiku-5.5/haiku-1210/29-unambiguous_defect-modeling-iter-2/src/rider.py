"""Rider model: state machine, movement and event logging.

Rider states (PRD 2.2):
    IDLE (0)        -> PICKING_UP (1) when an order is accepted
    PICKING_UP (1)  -> DELIVERING (2) on arrival at the restaurant
    DELIVERING (2)  -> IDLE (0) after delivery (or PICKING_UP for queued orders)

Events written to ``Rider.log`` are: "spawn", "accepted_order",
"arrived_at_merchant", "delivered_to_customer".
"""

import logging
import random

import globalvar
from config import RIDER_SPEED_MAX, RIDER_SPEED_MIN
from path_planner import PathPlanner

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "Idle",
    PICKING_UP: "Picking up",
    DELIVERING: "Delivering",
}

logger = logging.getLogger("dispatch.rider")


def _now():
    """Return the current simulated time from the global store."""
    return int(globalvar.get_value("simulated_time", 0) or 0)


class Rider:
    """A delivery rider that moves along streets and serves orders."""

    def __init__(self, rider_id):
        """Create a rider on a random street with a random speed.

        Args:
            rider_id (int): Unique rider identifier.
        """
        self.rider_id = int(rider_id)
        rng = random.Random(self.rider_id * 7919 + 17)
        self._planner = PathPlanner()
        self.speed = rng.randint(RIDER_SPEED_MIN, RIDER_SPEED_MAX)
        self.x, self.y = self._planner.random_road_point(rng)
        self.state = IDLE
        self.special_case = False
        self.orders = []
        self.route = []
        self.log = []
        self.distance_travelled = 0
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Properties and queries
    # ------------------------------------------------------------------
    @property
    def is_idle(self):
        """True when the rider has no active work."""
        return self.state == IDLE

    @property
    def position(self):
        """Current (x, y) position as a tuple."""
        return (self.x, self.y)

    def current_target(self):
        """Return the destination of the active order step, or None."""
        if not self.orders:
            return None
        order = self.orders[0]
        if self.state == PICKING_UP:
            return order.restaurant_pos
        return order.customer_pos

    def remaining_stops(self):
        """Return the ordered list of stops still to be visited.

        Returns:
            list[tuple[int, int]]: Restaurant and customer points of all
            queued orders, skipping a restaurant already visited.
        """
        stops = []
        for index, order in enumerate(self.orders):
            if index == 0 and self.state == DELIVERING:
                stops.append(order.customer_pos)
            else:
                stops.append(order.restaurant_pos)
                stops.append(order.customer_pos)
        return stops

    # ------------------------------------------------------------------
    # Movement and state machine
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick.

        Handles order acceptance, movement along the planned route, and
        state transitions when the current destination is reached.
        """
        if not self.orders:
            if self.state != IDLE:
                self.reset_to_idle()
            return
        if self.state == IDLE:
            self._begin_order(self.orders[0])
        budget = self.speed
        while budget > 0 and self.route:
            budget = self._advance(budget)
        if not self.route:
            self._on_arrival()

    def reset_to_idle(self):
        """Force the rider into the idle state and clear its route."""
        self.state = IDLE
        self.route = []
        self.special_case = False

    def resume_route(self):
        """Re-plan the route for the current order step (used after loading)."""
        self.route = []
        if not self.orders or self.state == IDLE:
            return
        target = self.current_target()
        if target is not None:
            self.route = self._planner.plan_route(self.position, target)

    def _begin_order(self, order):
        """Start serving ``order``: move to its restaurant."""
        self.state = PICKING_UP
        self._record("accepted_order", order.id)
        self.route = self._planner.plan_route(self.position, order.restaurant_pos)

    def _advance(self, budget):
        """Move along the first waypoint using at most ``budget`` units.

        Returns:
            int: Remaining movement budget for this tick.
        """
        tx, ty = self.route[0]
        dx = tx - self.x
        dy = ty - self.y
        if dx == 0 and dy == 0:
            self.route.pop(0)
            return budget
        # Special case: target directly above or below the rider.
        self.special_case = dx == 0
        if dx != 0:
            step = min(budget, abs(dx))
            self.x += step if dx > 0 else -step
        else:
            step = min(budget, abs(dy))
            self.y += step if dy > 0 else -step
        self.distance_travelled += step
        if self.orders:
            self.orders[0].add_distance(step)
        if (self.x, self.y) == (tx, ty):
            self.route.pop(0)
        return budget - step

    def _on_arrival(self):
        """Handle reaching the current destination."""
        if not self.orders:
            self.reset_to_idle()
            return
        order = self.orders[0]
        if self.state == PICKING_UP:
            self.state = DELIVERING
            self._record("arrived_at_merchant", order.id)
            self.route = self._planner.plan_route(self.position, order.customer_pos)
        elif self.state == DELIVERING:
            self.orders.pop(0)
            order.complete(_now())
            self._record("delivered_to_customer", order.id)
            self.route = []
            if self.orders:
                self._begin_order(self.orders[0])
            else:
                self.reset_to_idle()

    # ------------------------------------------------------------------
    # Logging and persistence helpers
    # ------------------------------------------------------------------
    def _record(self, event, order_id):
        """Append a status record to the rider log."""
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
        logger.debug("Rider %d %s order=%s", self.rider_id, event, order_id)

    def to_dict(self):
        """Serialize the rider into a JSON-compatible dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }
