"""Rider model: state machine, movement along streets and event logging.

State transitions:
    IDLE (0) -> PICKING_UP (1) when an order is assigned.
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant.
    DELIVERING (2) -> IDLE (0) on delivery (or PICKING_UP for a queued order).
"""

import logging

from globalvar import (
    DEFAULT_RIDER_SPEED,
    DELIVERY_FEE,
    HUB_POSITION,
    MAX_WAIT_TICKS,
    TRAIL_LIMIT,
    get_value,
    set_value,
)
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

_PLANNER = PathPlanner()


def _all_riders() -> list:
    """Return the list of riders currently registered in the global store."""
    return get_value("riders") or []


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current integer position on the 800x800 map.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders (the first one is the active order).
        special_case: True while moving straight toward a target directly
            above or below, or while forcing through a deadlock.
        route: Remaining waypoints of the current leg.
        target: Current destination position (restaurant or customer).
        log: List of event dictionaries with keys ``event`` and ``order_id``
            plus ``tick``, ``x``, ``y``, ``state`` and ``rider_id``.
        trail: Recorded positions used for route visualisation.
        distance_travelled: Total Manhattan distance moved.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the hub and log its spawn event.

        Args:
            rider_id: Unique positive integer identifier.

        Raises:
            TypeError: If ``rider_id`` is not an integer.
            ValueError: If ``rider_id`` is not positive.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise TypeError("rider_id must be an integer")
        if rider_id <= 0:
            raise ValueError("rider_id must be positive")
        self.rider_id = rider_id
        self.x, self.y = HUB_POSITION
        self.speed = DEFAULT_RIDER_SPEED
        self.state = IDLE
        self.orders: list = []
        self.special_case = False
        self.route: list = []
        self.target = None
        self.log: list = []
        self.trail: list = [(self.x, self.y)]
        self.wait_ticks = 0
        self.distance_travelled = 0
        self._record(EVENT_SPAWN, None)
        logger.info("Rider #%d spawned at %s", self.rider_id, (self.x, self.y))

    # ------------------------------------------------------------------
    # Logging helpers
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": get_value("tick", 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider #%d event=%s order=%s", self.rider_id, event, order_id)

    def _append_trail(self) -> None:
        """Store the current position in the bounded trail buffer."""
        self.trail.append((self.x, self.y))
        overflow = len(self.trail) - TRAIL_LIMIT
        if overflow > 0:
            del self.trail[:overflow]

    # ------------------------------------------------------------------
    # Order interface
    # ------------------------------------------------------------------
    def accept_order(self, order) -> None:
        """Handle an order that was appended to ``self.orders``.

        If the rider is idle, it starts the pickup leg toward the restaurant.
        Otherwise the order is queued and served after the current delivery.

        Args:
            order: The assigned ``Order`` object (already in ``self.orders``).

        Raises:
            ValueError: If the order is not in this rider's order list.
        """
        if not any(o is order for o in self.orders):
            raise ValueError("order must be appended to rider.orders first")
        self._record(EVENT_ACCEPTED, order.id)
        if self.state == IDLE:
            self._start_pickup()

    def _start_pickup(self) -> None:
        """Switch to PICKING_UP and plan the route to the active restaurant."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.status = "picking_up"
        self.target = order.res_pos
        self._set_route(order.res_pos)

    def _set_route(self, goal) -> None:
        """Plan a route from the current position to ``goal``."""
        start = (self.x, self.y)
        self.route = _PLANNER.plan(start, goal)
        self.special_case = _PLANNER.is_directly_above_or_below(start, goal)

    def _become_idle(self) -> None:
        """Reset the rider to the idle state."""
        self.state = IDLE
        self.route = []
        self.target = None
        self.special_case = False
        self.wait_ticks = 0

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _advance(self, budget: int) -> int:
        """Move along the current route using up to ``budget`` units.

        Returns:
            The unused movement budget.
        """
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            if (self.x, self.y) == (tx, ty):
                self.route.pop(0)
                continue
            dx = tx - self.x
            dy = ty - self.y
            step_x = (1 if dx > 0 else -1) * min(abs(dx), budget)
            self.x += step_x
            budget -= abs(step_x)
            step_y = (1 if dy > 0 else -1) * min(abs(dy), budget) if dy else 0
            self.y += step_y
            budget -= abs(step_y)
            self.distance_travelled += abs(step_x) + abs(step_y)
        return budget

    def _is_blocked(self) -> bool:
        """Return True if another rider occupies this rider's next cell."""
        if not self.route:
            return False
        here = (self.x, self.y)
        nxt = _PLANNER.next_step(here, self.route[0])
        if nxt == here:
            return False
        for other in _all_riders():
            if other is not self and (other.x, other.y) == nxt:
                return True
        return False

    def _handle_arrival(self) -> bool:
        """Process arrival at the current waypoint destination.

        Returns:
            True if a state transition produced a new route to follow.
        """
        if not self.orders:
            self._become_idle()
            return False

        order = self.orders[0]
        if self.state == PICKING_UP:
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
            self.state = DELIVERING
            order.status = "delivering"
            self.target = order.cus_pos
            self._set_route(order.cus_pos)
            return True

        if self.state == DELIVERING:
            self.orders.pop(0)
            order.complete(get_value("tick", 0))
            self._record(EVENT_DELIVERED, order.id)
            set_value("funds", get_value("funds", 0) + DELIVERY_FEE)
            logger.info("Order #%d delivered by rider #%d", order.id, self.rider_id)
            if self.orders:
                self._start_pickup()
                return True
            self._become_idle()
            return False

        return False

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles deadlock avoidance (waiting behind another rider), movement
        along the planned route and state transitions upon arrival.
        """
        if self.state == IDLE:
            return

        before = (self.x, self.y)
        if self._is_blocked():
            self.wait_ticks += 1
            if self.wait_ticks <= MAX_WAIT_TICKS:
                logger.debug("Rider #%d waiting for a path to clear", self.rider_id)
                return
            # Deadlock avoidance: force through after waiting too long.
            self.special_case = True
            logger.info("Rider #%d forcing through to avoid deadlock", self.rider_id)
        self.wait_ticks = 0

        remaining = self.speed
        while self.state != IDLE:
            if self.route:
                if remaining <= 0:
                    break
                remaining = self._advance(remaining)
                if self.route:
                    break
            if not self._handle_arrival():
                break

        if (self.x, self.y) != before:
            self._append_trail()

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------
    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }
