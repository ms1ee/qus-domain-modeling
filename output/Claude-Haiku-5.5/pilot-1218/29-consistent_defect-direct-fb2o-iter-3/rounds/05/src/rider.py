"""Rider model: state machine, street movement and event logging.

State machine:
    IDLE (0)        -> PICKING_UP (1)   when an order is assigned
                                        (event "accepted_order")
    PICKING_UP (1)  -> DELIVERING (2)   on arrival at the restaurant
                                        (event "arrived_at_merchant")
    DELIVERING (2)  -> IDLE (0)         on delivery completion
                                        (event "delivered_to_customer");
                                        the completed order is released from
                                        the rider's active list and kept in
                                        the global order history. If more
                                        orders remain, the rider returns to
                                        PICKING_UP on its next tick
                                        (event "accepted_order").
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

Point = Tuple[int, int]

logger = logging.getLogger(__name__)

RIDER_IDLE = 0
RIDER_PICKING_UP = 1
RIDER_DELIVERING = 2

STATE_NAMES = {
    RIDER_IDLE: "idle",
    RIDER_PICKING_UP: "picking up",
    RIDER_DELIVERING: "delivering",
}

# Initial rider attributes (PRD 2.1): speed 10 units/tick. The start point
# (450, 400) lies on the horizontal street y = 400 and is not an
# integer-hundred restaurant/customer location, so it is a valid road position.
DEFAULT_SPEED = 10
DEFAULT_START_X = 450
DEFAULT_START_Y = 400


def _current_tick() -> int:
    """Return the simulated clock value stored in the global table."""
    return int(globalvar.get_value("tick", 0) or 0)


class Rider:
    """A delivery rider that moves along streets and serves orders."""

    def __init__(self, rider_id: int, x: int = DEFAULT_START_X,
                 y: int = DEFAULT_START_Y,
                 speed: int = DEFAULT_SPEED) -> None:
        """Create a rider and log its "spawn" event.

        Args:
            rider_id: Unique rider identifier.
            x: Initial x coordinate.
            y: Initial y coordinate.
            speed: Movement speed in units per tick.
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = RIDER_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._route: List[Point] = []
        self._route_target: Optional[Point] = None
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Read-only helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Point:
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @property
    def location(self) -> Point:
        """Alias of ``position``: the current (x, y) location."""
        return (self.x, self.y)

    @property
    def pos(self) -> Point:
        """Alias of ``position``: the current (x, y) location."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self) -> List[Any]:
        """Return assigned orders that are not yet completed, in order."""
        return [o for o in self.orders if o.status != "completed"]

    def current_order(self) -> Optional[Any]:
        """Return the order the rider is currently serving, if any."""
        active = self.active_orders()
        return active[0] if active else None

    def remaining_stops(self) -> List[Point]:
        """Return the ordered list of stops still to be visited.

        The current order contributes only its customer location if the
        rider has already picked it up.
        """
        stops: List[Point] = []
        for index, order in enumerate(self.active_orders()):
            if index == 0 and self.state == RIDER_DELIVERING:
                stops.append(order.cus_pos)
            else:
                stops.append(order.res_pos)
                stops.append(order.cus_pos)
        return stops

    def planned_route(self) -> List[Point]:
        """Return the corner points of the route through all remaining stops."""
        return self._planner.plan_route(self.position, self.remaining_stops())

    # ------------------------------------------------------------------
    # State management
    # ------------------------------------------------------------------
    def sync_state(self) -> None:
        """Reconcile the state with the assigned orders.

        An idle rider with active orders starts picking up the first one;
        a busy rider without active orders becomes idle again.
        """
        active = self.active_orders()
        if self.state == RIDER_IDLE and active:
            first = active[0]
            self.state = RIDER_PICKING_UP
            first.status = "picking_up"
            self._route = []
            self._route_target = None
            self._record("accepted_order", first.id)
        elif self.state != RIDER_IDLE and not active:
            self.state = RIDER_IDLE
            self._route = []
            self._route_target = None

    def move(self) -> None:
        """Advance the rider by one tick.

        Performs state transitions and records their log entries when the
        rider reaches the restaurant or the customer.
        """
        self.sync_state()
        if self.state == RIDER_IDLE:
            return
        order = self.current_order()
        if order is None:
            self.sync_state()
            return
        target = order.res_pos if self.state == RIDER_PICKING_UP else order.cus_pos
        if self._route_target != target:
            self._route = self._planner.plan(self.position, target)
            self._route_target = target
            self.special_case = self.x == target[0] or self.y == target[1]
        (self.x, self.y), self._route = self._planner.advance(
            self.position, self._route, self.speed)
        if self.position == target:
            self._handle_arrival(order)

    def _handle_arrival(self, order: Any) -> None:
        """Apply the state transition for arriving at the current target."""
        if self.state == RIDER_PICKING_UP:
            self.state = RIDER_DELIVERING
            order.status = "delivering"
            self._record("arrived_at_merchant", order.id)
        elif self.state == RIDER_DELIVERING:
            order.complete(_current_tick())
            self._record("delivered_to_customer", order.id)
            # Release the order from the rider; it remains in the global
            # order history for reporting.
            if order in self.orders:
                self.orders.remove(order)
            self._route = []
            self._route_target = None
            self.state = RIDER_IDLE

    # ------------------------------------------------------------------
    # Logging and persistence
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s order=%s", self.rider_id, event, order_id)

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
            "log": list(self.log),
        }
