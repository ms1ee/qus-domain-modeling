"""Rider model: state machine, movement and order handling.

Rider states:
    0 (idle): available for new orders.
    1 (picking up): travelling to the restaurant.
    2 (delivering): travelling to the customer.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import (STATUS_COMPLETED, STATUS_DELIVERING,
                         STATUS_PICKING_UP, Order)
from path_planner import DEFAULT_PLANNER

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Initial attributes of a newly recruited rider (PRD section 2.1).
# The start point lies on a horizontal street (y is a grid line) between two
# intersections, so it is a road point rather than a restaurant/customer point
# (integer hundreds in both coordinates).
DEFAULT_SPEED = 10
START_X = 450
START_Y = 400


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        special_case: Flag raised during special movement (snap or direct
            vertical approach to a target).
        orders: Orders currently assigned to the rider and not yet
            completed.
        delivery_history: Completed orders, kept as delivery history.
        log: Chronological list of event dictionaries. Each entry contains
            at least the keys "event" and "order_id". Events are "spawn",
            "accepted_order", "arrived_at_merchant" and
            "delivered_to_customer".
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider located on a street at (450, 400).

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id: int = int(rider_id)
        self.x: int = START_X
        self.y: int = START_Y
        self.speed: int = DEFAULT_SPEED
        self.state: int = STATE_IDLE
        self.special_case: bool = False
        self.orders: List[Order] = []
        self.delivery_history: List[Order] = []
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Tuple[int, int]:
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _now(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    def _record(self, event: str, order_id: Optional[int],
                **extra: Any) -> None:
        """Append an event entry to the rider log.

        Args:
            event: Event name.
            order_id: Related order identifier, or None.
            extra: Additional fields to store with the entry.
        """
        entry: Dict[str, Any] = {
            "event": event,
            "order_id": order_id,
            "tick": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        entry.update(extra)
        self.log.append(entry)
        logger.info("rider %d event=%s order=%s", self.rider_id, event,
                    order_id)

    def current_order(self) -> Optional[Order]:
        """Return the order currently being served, or None.

        The current order is the earliest active (not completed) order.
        """
        for order in self.orders:
            if order.status != STATUS_COMPLETED:
                return order
        return None

    def active_order_count(self) -> int:
        """Return the number of active (not completed) orders."""
        return sum(1 for order in self.orders
                   if order.status != STATUS_COMPLETED)

    # ------------------------------------------------------------------
    # Order handling
    # ------------------------------------------------------------------
    def assign_order(self, order: Order) -> None:
        """Assign an order to this rider.

        The order is appended to ``orders``. An idle rider starts the pickup
        immediately; a busy rider queues the order.

        Args:
            order: The order to assign.
        """
        order.assign_to(self.rider_id)
        self.orders.append(order)
        if self.state == STATE_IDLE:
            self._start_pickup(order)
        else:
            self._record("accepted_order", order.id, queued=True)

    def _start_pickup(self, order: Order) -> None:
        """Transition to the picking-up state for ``order``."""
        self.state = STATE_PICKING_UP
        order.status = STATUS_PICKING_UP
        self._record("accepted_order", order.id, queued=False)

    def _travel(self, tx: int, ty: int) -> bool:
        """Advance one tick toward (tx, ty).

        Returns:
            True if the rider has reached the target after moving.
        """
        x, y, _used, special = DEFAULT_PLANNER.advance(
            self.x, self.y, tx, ty, self.speed)
        self.x, self.y = x, y
        self.special_case = special
        return (x, y) == (tx, ty)

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick, applying state transitions.

        Transitions:
            idle -> picking up: when an active order exists.
            picking up -> delivering: on arrival at the restaurant.
            delivering -> idle: on completing the delivery. The completed
                order is moved to ``delivery_history``. A rider with further
                queued orders starts the next pickup on the following tick.
        """
        if self.state == STATE_IDLE:
            order = self.current_order()
            if order is None:
                return
            self._start_pickup(order)
            return

        order = self.current_order()
        if order is None:
            logger.warning("rider %d busy without order, resetting to idle",
                           self.rider_id)
            self.state = STATE_IDLE
            self.special_case = False
            return

        if self.state == STATE_PICKING_UP:
            if self._travel(order.restaurant_x, order.restaurant_y):
                self.state = STATE_DELIVERING
                order.status = STATUS_DELIVERING
                self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            if self._travel(order.customer_x, order.customer_y):
                order.mark_completed(self._now())
                self.orders.remove(order)
                self.delivery_history.append(order)
                self._record("delivered_to_customer", order.id,
                             time_taken=order.time_taken)
                self.state = STATE_IDLE
                self.special_case = False

    def resync_state(self) -> Optional[str]:
        """Repair inconsistent state between ``state`` and the order list.

        Returns:
            A description of the repair performed, or None if consistent.
        """
        active = self.current_order()
        if active is None and self.state != STATE_IDLE:
            self.state = STATE_IDLE
            self.special_case = False
            return f"rider {self.rider_id} reset to idle (no active orders)"
        if active is not None and self.state == STATE_IDLE:
            self._start_pickup(active)
            return (f"rider {self.rider_id} resumed pickup of order "
                    f"{active.id}")
        return None

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.to_dict() for order in self.orders],
            "delivery_history": [order.to_dict()
                                 for order in self.delivery_history],
        }
