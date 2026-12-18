"""Rider model: movement, state transitions and event logging.

Rider states:
    0 = idle (no active order)
    1 = picking up (driving to the restaurant)
    2 = delivering (driving to the customer)

Every state transition is recorded in ``Rider.log`` as a dict containing at
least the keys ``"event"`` and ``"order_id"``.

An order is assigned to a rider by appending it to ``rider.orders``; the
transition from idle to picking up happens on the next call to ``move()``.
"""

import logging
from typing import Any, Dict, List, Optional

from globalvar import get_value
from order_model import (
    STATUS_ASSIGNED,
    STATUS_COMPLETED,
    STATUS_PENDING,
    DELIVERING,
    PICKING_UP,
    Order,
)
from path_planner import default_planner

logger = logging.getLogger(__name__)

# Initial rider attributes (PRD 2.1): location (400, 400), speed 10 units/tick.
RIDER_SPEED = 10
START_X = 400
START_Y = 400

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
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

_MAX_STEPS_PER_TICK = 100


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: All orders ever assigned to this rider (history included).
        special_case: True while moving in a straight line to the target.
        route: Remaining waypoints of the current leg.
        current_order: The order currently being executed, if any.
        log: Chronological list of status-change records.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at (400, 400) and log its spawn event.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = rider_id
        self.x = START_X
        self.y = START_Y
        self.speed = RIDER_SPEED
        self.state = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.route: List[tuple] = []
        self.current_order: Optional[Order] = None
        self.log: List[Dict[str, Any]] = []
        self._record(EVENT_SPAWN, None)

    # ------------------------------------------------------------------ #
    # Accessors
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> tuple:
        """Return the current (x, y) position as a tuple."""
        return (self.x, self.y)

    @property
    def location(self) -> tuple:
        """Alias of :attr:`position`."""
        return (self.x, self.y)

    @property
    def pos(self) -> tuple:
        """Alias of :attr:`position`."""
        return (self.x, self.y)

    @property
    def coords(self) -> tuple:
        """Alias of :attr:`position`."""
        return (self.x, self.y)

    @property
    def coordinates(self) -> tuple:
        """Alias of :attr:`position`."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def load(self) -> int:
        """Return the number of active (not completed) orders."""
        return len(self.active_orders())

    def is_available(self) -> bool:
        """Return True if the rider has no active orders."""
        return self.load() == 0

    # ------------------------------------------------------------------ #
    # Logging
    # ------------------------------------------------------------------ #
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change record to the rider's log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": get_value("simulated_time", 0),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        logger.debug("Rider %s: %s (order %s) at (%s, %s)",
                     self.rider_id, event, order_id, self.x, self.y)

    # ------------------------------------------------------------------ #
    # Movement and state machine
    # ------------------------------------------------------------------ #
    def move(self) -> None:
        """Advance the rider by one tick.

        Performs the state transitions:
            idle -> picking up when a queued order is accepted;
            picking up -> delivering on arrival at the restaurant;
            delivering -> idle on delivery to the customer.

        Arrival is processed on the same tick the target is reached.
        """
        if self.current_order is None and not self._activate_next_order():
            return
        budget = self.speed
        steps = 0
        while self.current_order is not None:
            steps += 1
            if steps > _MAX_STEPS_PER_TICK:
                logger.error("Rider %s exceeded step limit; stopping tick",
                             self.rider_id)
                break
            if self.route:
                if budget <= 0:
                    break
                budget = self._advance(budget)
                if self.route:
                    break
            # The current leg's target has been reached.
            self._on_arrival()

    def _activate_next_order(self) -> bool:
        """Accept the nearest queued order (multi-destination optimisation).

        Orders appended to ``self.orders`` that are still pending or already
        assigned are both eligible.

        Returns:
            True if an order was activated, False otherwise.
        """
        candidates = [o for o in self.orders
                      if o.status in (STATUS_PENDING, STATUS_ASSIGNED)]
        if not candidates:
            return False
        index = default_planner.nearest_index(
            self.position, [o.restaurant_pos for o in candidates])
        order = candidates[index]
        if order.rider_id is None:
            order.rider_id = self.rider_id
        order.status = PICKING_UP
        self.current_order = order
        self.state = STATE_PICKING_UP
        self.route, self.special_case = default_planner.plan_route(
            self.position, order.restaurant_pos)
        self._record(EVENT_ACCEPTED, order.id)
        return True

    def _on_arrival(self) -> None:
        """Handle reaching the current leg's target."""
        order = self.current_order
        if order is None:
            return
        if self.state == STATE_PICKING_UP:
            order.status = DELIVERING
            self.state = STATE_DELIVERING
            self.route, self.special_case = default_planner.plan_route(
                self.position, order.customer_pos)
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
        elif self.state == STATE_DELIVERING:
            order.complete(get_value("simulated_time", 0))
            self.state = STATE_IDLE
            self.current_order = None
            self.route = []
            self.special_case = False
            self._record(EVENT_DELIVERED, order.id)
        else:
            logger.error("Rider %s arrived in unexpected state %s",
                         self.rider_id, self.state)
            self.route = []

    def _advance(self, budget: int) -> int:
        """Move along the current route using up to ``budget`` units.

        Movement is axis-aligned: the rider first closes the x distance to the
        next waypoint, then the y distance, so it always follows streets.

        Returns:
            The unused movement budget.
        """
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            if (self.x, self.y) == (tx, ty):
                self.route.pop(0)
                continue
            if self.x != tx:
                step = min(budget, abs(tx - self.x))
                self.x += step if tx > self.x else -step
            else:
                step = min(budget, abs(ty - self.y))
                self.y += step if ty > self.y else -step
            budget -= step
            if (self.x, self.y) == (tx, ty):
                self.route.pop(0)
        return budget

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
        }
