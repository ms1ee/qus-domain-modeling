"""Rider entity: state machine, order handling and street movement.

Rider states:
    0 = idle (available for new orders)
    1 = picking up (en route to the restaurant)
    2 = delivering (en route to the customer)

The events recorded in ``Rider.log`` are "spawn", "accepted_order",
"arrived_at_merchant" and "delivered_to_customer".
"""

from __future__ import annotations

import logging
from typing import Any

import globalvar
from order_model import (
    STATUS_ASSIGNED,
    STATUS_COMPLETED,
    STATUS_DELIVERING,
    STATUS_PENDING,
    STATUS_PICKING_UP,
    Order,
)
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

RIDER_START_X = 400
RIDER_START_Y = 400
# Initial speed of a newly created rider (units/tick), per the
# "Initial Rider Attributes" specification.
RIDER_SPEED = 10

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

_UNSTARTED_STATUSES = (STATUS_PENDING, STATUS_ASSIGNED)


def _current_tick() -> int:
    """Return the current simulation tick from the global store."""
    return int(globalvar.get_value("current_tick") or 0)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates on the 800x800 map.
        speed: Movement budget in units per tick.
        state: Current status enum (0, 1 or 2).
        orders: All orders ever assigned to this rider, including completed
            ones (kept as delivery history).
        special_case: True while following a straight, single-street route.
        log: Chronological list of status-change records (dictionaries with
            at least the keys "event" and "order_id").
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the default start position in idle state.

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id: int = int(rider_id)
        self.x: int = RIDER_START_X
        self.y: int = RIDER_START_Y
        self.speed: int = RIDER_SPEED
        self.state: int = STATE_IDLE
        self.orders: list[Order] = []
        self.special_case: bool = False
        self.log: list[dict[str, Any]] = []

        self._planner = PathPlanner()
        self._route: list[tuple[int, int]] = []
        self._current_order: Order | None = None
        self._order_distance: float = 0.0
        self._total_distance: float = 0.0

        self._log("spawn", None)
        logger.debug("Rider %d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
            f"state={self.state_name})"
        )

    @property
    def position(self) -> tuple[int, int]:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def total_distance(self) -> float:
        """Return the total distance travelled by this rider."""
        return self._total_distance

    def active_order_count(self) -> int:
        """Return the number of orders not yet completed."""
        return sum(1 for order in self.orders if order.status != STATUS_COMPLETED)

    def has_assigned_order(self) -> bool:
        """Return True if an order is waiting to be started."""
        return any(order.status in _UNSTARTED_STATUSES for order in self.orders)

    def is_idle(self) -> bool:
        """Return True if the rider can accept a new order immediately."""
        return self.state == STATE_IDLE and not self.has_assigned_order()

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles all state transitions:
        idle -> picking up when an order is accepted,
        picking up -> delivering on arrival at the restaurant,
        delivering -> picking up when another order is queued (otherwise
        idle) on completion of a delivery.
        """
        if self.state == STATE_IDLE:
            order = self._next_unstarted_order()
            if order is None:
                return
            self._begin_pickup(order)

        if self.state == STATE_PICKING_UP:
            self._advance()
            if not self._route:
                self._arrive_at_merchant()
            return

        if self.state == STATE_DELIVERING:
            self._advance()
            if not self._route:
                self._complete_delivery()

    def recover_state(self) -> bool:
        """Repair an inconsistent state where no active order exists.

        Returns:
            True if the state had to be repaired.
        """
        if self.state != STATE_IDLE and self._current_order is None:
            logger.warning("Rider %d recovered to idle state.", self.rider_id)
            self.state = STATE_IDLE
            self._route = []
            self.special_case = False
            return True
        return False

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "total_distance": round(self._total_distance, 2),
            "orders": [order.id for order in self.orders],
        }

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _next_unstarted_order(self) -> Order | None:
        """Return the earliest order that has not been started yet."""
        for order in self.orders:
            if order.status in _UNSTARTED_STATUSES:
                return order
        return None

    def _begin_pickup(self, order: Order) -> None:
        """Transition idle -> picking up for ``order``."""
        self._current_order = order
        order.status = STATUS_PICKING_UP
        if order.rider_id is None:
            order.rider_id = self.rider_id
        self.state = STATE_PICKING_UP
        self._order_distance = 0.0
        target = order.restaurant_pos
        self._route = self._planner.plan_route(self.position, target)
        self.special_case = PathPlanner.is_straight(self.position, target)
        self._log("accepted_order", order.id)

    def _arrive_at_merchant(self) -> None:
        """Transition picking up -> delivering on reaching the restaurant."""
        order = self._current_order
        if order is None:
            return
        self.state = STATE_DELIVERING
        order.status = STATUS_DELIVERING
        target = order.customer_pos
        self._route = self._planner.plan_route(self.position, target)
        self.special_case = PathPlanner.is_straight(self.position, target)
        self._log("arrived_at_merchant", order.id)

    def _complete_delivery(self) -> None:
        """Finish the current order and release the rider.

        If another order is already queued, the rider moves straight on to
        picking it up (delivering -> picking up); otherwise it becomes idle.
        """
        order = self._current_order
        if order is None:
            self.state = STATE_IDLE
            return
        order.complete(_current_tick(), self._order_distance)
        self.state = STATE_IDLE
        self._current_order = None
        self.special_case = False
        self._route = []
        self._log("delivered_to_customer", order.id)

        next_order = self._next_unstarted_order()
        if next_order is not None:
            self._begin_pickup(next_order)

    def _advance(self) -> None:
        """Spend the per-tick speed budget moving along the current route.

        Route segments are axis-aligned, so each step changes exactly one
        coordinate.
        """
        budget = self.speed
        while budget > 0 and self._route:
            tx, ty = self._route[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx == 0 and dy == 0:
                self._route.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            self._order_distance += step
            self._total_distance += step
            if (self.x, self.y) == (tx, ty):
                self._route.pop(0)

    def _log(self, event: str, order_id: int | None) -> None:
        """Append a status-change record to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state_name,
        }
        self.log.append(entry)
        logger.info("Rider %d %s order=%s", self.rider_id, event, order_id)
