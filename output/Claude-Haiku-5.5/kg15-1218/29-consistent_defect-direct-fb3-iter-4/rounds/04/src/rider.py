"""Rider model: state machine, movement and delivery history.

Rider states:
    0 idle, 1 picking up (heading to restaurant), 2 delivering (heading to customer).

Transitions:
    idle -> picking up when an order is accepted,
    picking up -> delivering on arrival at the restaurant,
    delivering -> picking up (or idle) on delivery to the customer.

Log structure:
    ``log`` holds dict entries with exactly the keys ``"event"`` and ``"order_id"``.
    ``details`` holds the same events with time and position information for display.
"""

import logging
from typing import Any, Dict, List, Optional, Sequence, Set, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

# Initial attributes for newly recruited riders (PRD 2.1): speed 10 units/tick.
RIDER_SPEED = 10
# Riders are initialised on a road at the centre of grid cell (4, 4), following
# PRD 2.1 ("riders are initialized on a road") and PRD 3.4 (cell centre formula).
START_X = 450
START_Y = 450
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


class Position(tuple):
    """An ``(x, y)`` pair that also compares equal to a two-item list."""

    def __new__(cls, x: int, y: int) -> "Position":
        return super().__new__(cls, (x, y))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, list):
            return list(self) == other
        return tuple.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    __hash__ = tuple.__hash__


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0, 1 or 2).
        orders: All assigned orders, including completed ones (history).
        special_case: True while the rider is directly above or below its target.
        log: Event records, each a dict with keys "event" and "order_id".
        details: Detailed event records with time, position and state.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider on the road at the default start position.

        Args:
            rider_id: Unique identifier of the rider.
        """
        self.rider_id = rider_id
        self.x = START_X
        self.y = START_Y
        self.speed = RIDER_SPEED
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.details: List[Dict[str, Any]] = []
        self._accepted_ids: Set[int] = set()
        self._planner = PathPlanner()
        self._record("spawn", None)

    @property
    def location(self) -> Tuple[int, int]:
        """Return the current ``(x, y)`` position."""
        return Position(self.x, self.y)

    @property
    def position(self) -> Tuple[int, int]:
        """Return the current ``(x, y)`` position (alias of ``location``)."""
        return Position(self.x, self.y)

    def active_orders(self) -> List[Any]:
        """Return orders that are not yet completed, in assignment order."""
        return [order for order in self.orders if order.status != "completed"]

    def current_order(self) -> Optional[Any]:
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def is_idle(self) -> bool:
        """Return True if the rider is idle and has no active orders."""
        return self.state == STATE_IDLE and not self.active_orders()

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event to ``log`` and its detailed record to ``details``.

        Args:
            event: Event name.
            order_id: Related order ID or None.
        """
        self.log.append({"event": event, "order_id": order_id})
        self.details.append(
            {
                "event": event,
                "order_id": order_id,
                "time": int(globalvar.get_value("tick", 0) or 0),
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )
        logger.debug("rider %s: %s order=%s", self.rider_id, event, order_id)

    def _register_new_orders(self) -> None:
        """Log an accepted_order event for each newly assigned order."""
        for order in self.active_orders():
            if order.id not in self._accepted_ids:
                self._accepted_ids.add(order.id)
                if order.status == "assigned":
                    order.status = "picking_up"
                self._record("accepted_order", order.id)

    def _arrive_at_merchant(self, order: Any) -> None:
        """Handle arrival at the restaurant: picking up -> delivering.

        Args:
            order: The order whose restaurant was reached.
        """
        self.state = STATE_DELIVERING
        order.status = "delivering"
        self._record("arrived_at_merchant", order.id)

    def _deliver(self, order: Any) -> None:
        """Handle delivery to the customer: delivering -> picking up or idle.

        Args:
            order: The order that was delivered.
        """
        order.complete(int(globalvar.get_value("tick", 0) or 0))
        self.state = STATE_PICKING_UP if self.current_order() is not None else STATE_IDLE
        self._record("delivered_to_customer", order.id)

    def move(self) -> None:
        """Advance the rider by one tick.

        Accepts newly assigned orders, moves up to ``speed`` units along the
        street grid, and processes arrivals at restaurants and customers,
        including multiple stops within the same tick.
        """
        self._register_new_orders()
        if self.current_order() is None:
            self.state = STATE_IDLE
            self.special_case = False
            return

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP

        remaining = self.speed
        while True:
            order = self.current_order()
            if order is None:
                break
            if self.state == STATE_PICKING_UP:
                target = order.res_pos
                if (self.x, self.y) == tuple(target):
                    self._arrive_at_merchant(order)
                    continue
            else:
                target = order.cus_pos
                if (self.x, self.y) == tuple(target):
                    self._deliver(order)
                    continue
            if remaining <= 0:
                break
            self.x, self.y = self._planner.next_step(self.x, self.y, target[0], target[1])
            remaining -= 1

        order = self.current_order()
        if order is None:
            self.special_case = False
        else:
            goal = order.res_pos if self.state == STATE_PICKING_UP else order.cus_pos
            self.special_case = self._planner.is_directly_above_or_below(
                self.x, self.y, goal[0], goal[1]
            )

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "log": list(self.log),
            "details": list(self.details),
        }
