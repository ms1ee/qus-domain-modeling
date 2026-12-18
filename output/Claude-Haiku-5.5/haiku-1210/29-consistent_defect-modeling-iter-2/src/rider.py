"""Rider model: movement, state transitions and status logging.

Rider states:
    0 = idle, 1 = picking up (heading to restaurant),
    2 = delivering (heading to customer).
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import STATUS_DELIVERING, STATUS_PICKING_UP, Order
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
SPAWN_X = 400
SPAWN_Y = 400


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement budget in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders, including completed ones as history.
        special_case: True when the rider is aligned with its target
            (directly above, below or beside it).
        log: Status change records; each entry is a dict with at least the
            keys "event" and "order_id".
    """

    def __init__(self, rider_id: int, x: int = SPAWN_X, y: int = SPAWN_Y,
                 speed: int = DEFAULT_SPEED) -> None:
        """Create a rider on a road and log its spawn event.

        Args:
            rider_id: Unique identifier of the rider.
            x: Initial x coordinate (default 400).
            y: Initial y coordinate (default 400).
            speed: Units moved per tick (default 20).
        """
        self.rider_id: int = rider_id
        self.x: int = x
        self.y: int = y
        self.speed: int = speed
        self.state: int = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Tuple[int, int]:
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @property
    def current_order(self) -> Optional[Order]:
        """Return the order being served now (first non-completed order)."""
        for order in self.orders:
            if order.status != "completed":
                return order
        return None

    @property
    def active_order_count(self) -> int:
        """Return the number of orders not yet completed."""
        return sum(1 for order in self.orders if order.status != "completed")

    def _now(self) -> int:
        """Return the current simulated tick."""
        return globalvar.get_value("current_time") or 0

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status change record to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s (order %s) at tick %s",
                     self.rider_id, event, order_id, entry["time"])

    def _travel(self, target: Tuple[int, int]) -> None:
        """Move up to ``speed`` units along streets toward the target."""
        tx, ty = target
        budget = self.speed
        while budget > 0 and self.position != target:
            dx, dy = self._planner.next_step(self.x, self.y, tx, ty)
            if dx == 0 and dy == 0:
                break
            self.x += dx
            self.y += dy
            budget -= 1
        self.special_case = (self.position != target
                             and PathPlanner.is_aligned(self.x, self.y, tx, ty))

    # ------------------------------------------------------------------
    # Public behaviour
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles state transitions:
            idle -> picking up   when an order is assigned (logs accepted_order)
            picking up -> delivering on reaching the restaurant
                                 (logs arrived_at_merchant)
            delivering -> picking up (next order) or idle on delivery
                                 (logs delivered_to_customer)
        """
        if self.state == STATE_IDLE:
            order = self.current_order
            if order is None:
                return
            self.state = STATE_PICKING_UP
            order.status = STATUS_PICKING_UP
            self._record("accepted_order", order.id)

        order = self.current_order
        if order is None:
            logger.warning("Rider %s in state %s without orders; resetting",
                           self.rider_id, self.state)
            self.state = STATE_IDLE
            self.special_case = False
            return

        target = (order.restaurant_pos if self.state == STATE_PICKING_UP
                  else order.customer_pos)
        self._travel(target)
        if self.position != target:
            return

        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = STATUS_DELIVERING
            self._record("arrived_at_merchant", order.id)
        else:
            order.complete(self._now())
            self._record("delivered_to_customer", order.id)
            next_order = self.current_order
            if next_order is None:
                self.state = STATE_IDLE
                self.special_case = False
            else:
                self.state = STATE_PICKING_UP
                next_order.status = STATUS_PICKING_UP
                self._record("accepted_order", next_order.id)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the rider to a JSON-compatible dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": self.log,
        }
