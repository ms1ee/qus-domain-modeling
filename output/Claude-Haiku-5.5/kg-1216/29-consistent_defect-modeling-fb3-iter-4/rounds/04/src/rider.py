"""Rider model: movement, state transitions and event logging.

Rider states:
    0 - idle (no active order).
    1 - picking up (en route to the restaurant).
    2 - delivering (en route to the customer).

Each call to ``move()`` advances the rider by one tick. State transitions and
log entries happen inside ``move()``. Log events are "spawn",
"accepted_order", "arrived_at_merchant" and "delivered_to_customer".
"""

from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import (STATUS_ASSIGNED, STATUS_COMPLETED, STATUS_DELIVERING,
                         STATUS_PENDING, STATUS_PICKING_UP, Order)
from path_planner import PathPlanner

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}
DEFAULT_SPEED = 10
START_X = 400
START_Y = 400
UNFINISHED_STATUSES = (STATUS_PENDING, STATUS_ASSIGNED, STATUS_PICKING_UP,
                       STATUS_DELIVERING)
ACTIVE_STATUSES = (STATUS_PICKING_UP, STATUS_DELIVERING)
NEW_ORDER_STATUSES = (STATUS_PENDING, STATUS_ASSIGNED)

_planner = PathPlanner()


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position.
        speed: Units travelled per tick.
        state: Current state (0, 1 or 2).
        orders: All orders ever assigned, including completed ones (history).
        special_case: True when the rider is directly above or below its target.
        log: List of event dictionaries with keys "event" and "order_id".
    """

    def __init__(self, rider_id: int, x: int = START_X, y: int = START_Y,
                 speed: int = DEFAULT_SPEED) -> None:
        """Create a rider on a road and log its spawn event.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (default 400).
            y: Initial y coordinate (default 400).
            speed: Units per tick (default 10).
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._record("spawn")

    @property
    def position(self) -> Tuple[int, int]:
        """Current position as an (x, y) tuple."""
        return self.x, self.y

    @property
    def location(self) -> Tuple[int, int]:
        """Alias of ``position``."""
        return self.x, self.y

    @property
    def pos(self) -> Tuple[int, int]:
        """Alias of ``position``."""
        return self.x, self.y

    @property
    def coordinates(self) -> Tuple[int, int]:
        """Alias of ``position``."""
        return self.x, self.y

    def _now(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("current_time", 0))

    def _record(self, event: str, order_id: Optional[int] = None,
                now: Optional[int] = None) -> None:
        """Append an event entry to the rider log."""
        if now is None:
            now = self._now()
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": now,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def active_order(self) -> Optional[Order]:
        """Return the order currently being served, or None.

        The active order is the first order in the list that is being picked up
        or delivered. Orders are served in assignment sequence.
        """
        for order in self.orders:
            if order.status in ACTIVE_STATUSES:
                return order
        return None

    def active_orders_count(self) -> int:
        """Return the number of unfinished orders (pending, assigned or in progress)."""
        return sum(1 for order in self.orders if order.status in UNFINISHED_STATUSES)

    def target_for(self, order: Order) -> Tuple[int, int]:
        """Return the current destination for the given order."""
        if order.status == STATUS_PICKING_UP:
            return order.restaurant
        return order.customer

    def expected_state(self) -> int:
        """Return the state implied by the active order (0, 1 or 2)."""
        active = self.active_order()
        if active is None:
            return STATE_IDLE
        if active.status == STATUS_PICKING_UP:
            return STATE_PICKING_UP
        return STATE_DELIVERING

    def _accept_new_orders(self, now: int) -> None:
        """Accept newly appended orders and log them as accepted."""
        for order in self.orders:
            if order.status in NEW_ORDER_STATUSES:
                order.mark_accepted()
                self._record("accepted_order", order.id, now)

    def _arrive(self, order: Order, now: int) -> None:
        """Handle arrival at the current destination of an order."""
        if order.status == STATUS_PICKING_UP:
            order.mark_picked_up()
            self._sync_state()
            self._record("arrived_at_merchant", order.id, now)
        elif order.status == STATUS_DELIVERING:
            order.complete(now)
            self._sync_state()
            self._record("delivered_to_customer", order.id, now)

    def _sync_state(self) -> None:
        """Synchronise ``state`` and ``special_case`` with the active order."""
        self.state = self.expected_state()
        active = self.active_order()
        if active is None:
            self.special_case = False
        else:
            tx, ty = self.target_for(active)
            self.special_case = self.x == tx and self.y != ty

    def move(self) -> List[Tuple[int, int]]:
        """Advance the rider by one tick.

        Steps performed:
            1. Accept newly assigned orders (logs "accepted_order").
            2. Move up to ``speed`` units along streets toward the target.
            3. On arrival at the restaurant, switch to delivering
               (logs "arrived_at_merchant").
            4. On arrival at the customer, complete the order
               (logs "delivered_to_customer") and release the rider.

        Returns:
            List of positions visited during this tick (may be empty).
        """
        now = self._now()
        self._accept_new_orders(now)
        visited: List[Tuple[int, int]] = []
        active = self.active_order()
        if active is not None:
            tx, ty = self.target_for(active)
            budget = self.speed
            while budget > 0 and (self.x, self.y) != (tx, ty):
                nx, ny, used = _planner.next_step(self.x, self.y, tx, ty, budget)
                if used == 0:
                    break
                self.x, self.y = nx, ny
                budget -= used
                visited.append((nx, ny))
            if (self.x, self.y) == (tx, ty):
                self._arrive(active, now)
        self._sync_state()
        return visited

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
        }
