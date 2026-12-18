"""Rider entity: state machine, movement and delivery event log.

A rider is idle (0) until an order is appended to ``rider.orders``. On the
next call to :meth:`Rider.move` it accepts the order and drives to the
restaurant (1), then to the customer (2). Completed orders stay in
``rider.orders`` as delivery history.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar

LOGGER = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

RIDER_SPEED = 10
# Grid-cell centre of the (400, 400) cell per the PRD grid-centre rule:
# center = (value // 100) * 100 + 50.
START_X = 450
START_Y = 450
GRID_CELL = 100


def current_time() -> int:
    """Return the simulated time (tick count) stored globally."""
    value = globalvar.get_value("current_time")
    return int(value) if value is not None else 0


def _advance_along_streets(x: int, y: int, tx: int, ty: int,
                           budget: int) -> Tuple[int, int]:
    """Move from (x, y) towards (tx, ty) along street grid lines.

    Streets are the lines whose x or y is a multiple of the cell size. A rider
    on a horizontal street moves horizontally first; otherwise it moves
    vertically. A rider off the streets first moves vertically to reach one.

    Args:
        x: Current x coordinate.
        y: Current y coordinate.
        tx: Target x coordinate.
        ty: Target y coordinate.
        budget: Maximum units to travel this tick.

    Returns:
        The new ``(x, y)`` position.
    """
    budget = int(budget)
    while budget > 0 and (x, y) != (tx, ty):
        if x != tx and (y % GRID_CELL == 0 or y == ty):
            delta = min(budget, abs(tx - x))
            x += delta if tx > x else -delta
        elif y != ty:
            delta = min(budget, abs(ty - y))
            y += delta if ty > y else -delta
        else:
            delta = min(budget, abs(tx - x))
            x += delta if tx > x else -delta
        budget -= delta
    return x, y


class Rider:
    """A delivery rider that moves on the street grid and serves orders."""

    def __init__(self, rider_id: int, x: int = START_X, y: int = START_Y,
                 speed: int = RIDER_SPEED) -> None:
        """Create a rider and log its spawn event.

        Args:
            rider_id: Unique identifier of the rider.
            x: Initial x coordinate (defaults to 450, the (400, 400) cell centre).
            y: Initial y coordinate (defaults to 450, the (400, 400) cell centre).
            speed: Movement speed in units per tick (defaults to 10).
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    @property
    def location(self) -> Tuple[int, int]:
        """Return the current position as ``(x, y)``."""
        return (self.x, self.y)

    @property
    def position(self) -> Tuple[int, int]:
        """Return the current position as ``(x, y)`` (alias of location)."""
        return (self.x, self.y)

    @property
    def pos(self) -> Tuple[int, int]:
        """Return the current position as ``(x, y)`` (short alias)."""
        return (self.x, self.y)

    def state_name(self) -> str:
        """Return a human readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self) -> List[Any]:
        """Return orders that are assigned but not yet completed."""
        return [order for order in self.orders if order.status != "completed"]

    def current_order(self) -> Optional[Any]:
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def is_idle(self) -> bool:
        """Return True if the rider is available for a new order."""
        return self.state == STATE_IDLE and self.current_order() is None

    def target_for(self, order: Any) -> Tuple[int, int]:
        """Return the destination of the rider for the given order.

        Picking up heads to the restaurant; delivering heads to the customer.
        """
        if self.state == STATE_DELIVERING or order.picked_up:
            return (order.customer_x, order.customer_y)
        return (order.restaurant_x, order.restaurant_y)

    # ------------------------------------------------------------------
    # Movement and state transitions
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the transitions Idle -> Picking Up, Picking Up -> Delivering
        and Delivering -> Picking Up / Idle, and writes the matching log
        entries.
        """
        if self.state == STATE_IDLE:
            order = self.current_order()
            if order is None:
                self.special_case = False
                return
            self.state = STATE_PICKING_UP
            self._record("accepted_order", order)

        order = self.current_order()
        if order is None:
            self._become_idle()
            return

        if self.state == STATE_PICKING_UP and order.picked_up:
            self.state = STATE_DELIVERING

        target = self.target_for(order)
        if self.location != target:
            self._step_towards(target)
        if self.location == self.target_for(order):
            self._handle_arrival(order)

    def _step_towards(self, target: Tuple[int, int]) -> None:
        """Move up to ``speed`` units along the street grid towards target."""
        tx, ty = target
        # Rider is directly above/below or beside the target on one axis.
        self.special_case = (self.x == tx) != (self.y == ty)
        self.x, self.y = _advance_along_streets(self.x, self.y, tx, ty,
                                                self.speed)

    def _handle_arrival(self, order: Any) -> None:
        """Process arrival at the current destination."""
        if self.state == STATE_PICKING_UP:
            order.mark_picked_up()
            self.state = STATE_DELIVERING
            self._record("arrived_at_merchant", order)
        elif self.state == STATE_DELIVERING:
            order.complete(current_time())
            self._record("delivered_to_customer", order)
            next_order = self.current_order()
            if next_order is None:
                self._become_idle()
            elif next_order.picked_up:
                self.state = STATE_DELIVERING
            else:
                self.state = STATE_PICKING_UP
                self._record("accepted_order", next_order)

    def _become_idle(self) -> None:
        """Set the rider to idle and clear the special-case flag."""
        self.state = STATE_IDLE
        self.special_case = False

    def _record(self, event: str, order: Optional[Any]) -> None:
        """Append a status-change entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order.id if order is not None else None,
            "time": current_time(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the rider for JSON persistence."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
        }
