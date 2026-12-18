"""Rider model: state machine, movement and event log.

Rider states:
    0 -- idle (available for new orders)
    1 -- picking up (en route to the restaurant)
    2 -- delivering (en route to the customer)

Orders are assigned by appending them to ``rider.orders`` (optionally via
:meth:`OrderManager.assign`). The transitions happen inside
:meth:`Rider.move`, which is called once per tick.
"""
from __future__ import annotations

import logging
from typing import Any, Optional

import globalvar
from config import RIDER_SPEED, RIDER_START_X, RIDER_START_Y
from order_model import (
    STATUS_ASSIGNED,
    STATUS_COMPLETED,
    STATUS_DELIVERING,
    STATUS_PENDING,
    STATUS_PICKING_UP,
    Order,
)
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Orders that have been handed to a rider but not yet accepted by it.
_QUEUED_STATUSES = (STATUS_PENDING, STATUS_ASSIGNED)


def _configured_value(key: str, fallback: int) -> int:
    """Read an integer parameter from the active configuration.

    Args:
        key: Configuration key name.
        fallback: Value used when the key is missing or invalid.

    Returns:
        The configured integer, or ``fallback``.
    """
    config = globalvar.get_value("config", {}) or {}
    value = config.get(key, fallback) if isinstance(config, dict) else fallback
    if isinstance(value, bool) or not isinstance(value, int):
        return fallback
    return value


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: All orders ever assigned to this rider (delivery history
            included).
        special_case: True while moving directly above/below a target.
        current_order: The order currently being served, or None.
        log: Chronological list of event dictionaries. Each entry has the
            keys "event", "order_id", "tick", "rider_id", "x", "y" and
            "state".
    """

    def __init__(
        self,
        rider_id: int,
        speed: Optional[int] = None,
        x: Optional[int] = None,
        y: Optional[int] = None,
    ) -> None:
        """Create a rider and log its spawn event.

        Omitted parameters take their values from the active configuration
        (``rider_speed``, ``rider_start_x``, ``rider_start_y``), which default
        to speed 10 and the start point (400, 400).

        Args:
            rider_id: Unique identifier.
            speed: Movement speed in units per tick.
            x: Initial x coordinate.
            y: Initial y coordinate.
        """
        self.rider_id: int = int(rider_id)
        self.x: int = int(x if x is not None else _configured_value("rider_start_x", RIDER_START_X))
        self.y: int = int(y if y is not None else _configured_value("rider_start_y", RIDER_START_Y))
        self.speed: int = int(speed if speed is not None else _configured_value("rider_speed", RIDER_SPEED))
        self.state: int = STATE_IDLE
        self.orders: list[Order] = []
        self.special_case: bool = False
        self.current_order: Optional[Order] = None
        self.log: list[dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    @property
    def position(self) -> tuple[int, int]:
        """Current position as (x, y)."""
        return (self.x, self.y)

    @property
    def location(self) -> tuple[int, int]:
        """Current location as (x, y)."""
        return (self.x, self.y)

    @property
    def pos(self) -> tuple[int, int]:
        """Alias of :attr:`position`."""
        return (self.x, self.y)

    @property
    def coords(self) -> tuple[int, int]:
        """Alias of :attr:`position`."""
        return (self.x, self.y)

    @property
    def coordinates(self) -> tuple[int, int]:
        """Alias of :attr:`position`."""
        return (self.x, self.y)

    def get_position(self) -> tuple[int, int]:
        """Return the current position as (x, y)."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def pending_orders(self) -> list[Order]:
        """Return orders handed to this rider but not yet accepted."""
        return [order for order in self.orders if order.status in _QUEUED_STATUSES]

    def active_orders(self) -> list[Order]:
        """Return orders that have not been completed yet."""
        return [order for order in self.orders if order.status != STATUS_COMPLETED]

    def is_available(self) -> bool:
        """Return True if the rider is idle and has no queued orders."""
        return self.state == STATE_IDLE and not self.pending_orders()

    def move(self) -> None:
        """Advance the rider by one tick.

        Performs, in order:
          1. Idle riders with a queued order accept it (idle -> picking up,
             event "accepted_order").
          2. The rider moves up to ``speed`` units toward the current target
             (restaurant while picking up, customer while delivering).
          3. On reaching the restaurant: picking up -> delivering (event
             "arrived_at_merchant").
          4. On reaching the customer: the order is completed (event
             "delivered_to_customer"); the next queued order is accepted
             (delivering -> picking up) or the rider becomes idle.
        """
        if self.state == STATE_IDLE:
            next_order = self._next_queued()
            if next_order is None:
                self.special_case = False
                return
            self._accept(next_order)

        order = self.current_order
        if order is None:
            # Consistency recovery: a non-idle rider without an order is idle.
            self.state = STATE_IDLE
            self.special_case = False
            return

        if self.state == STATE_PICKING_UP:
            target = order.restaurant_pos
        else:
            target = order.customer_pos

        self.x, self.y, self.special_case = self._planner.next_position(
            self.x, self.y, target[0], target[1], self.speed
        )
        if (self.x, self.y) != target:
            return

        if self.state == STATE_PICKING_UP:
            order.status = STATUS_DELIVERING
            self.state = STATE_DELIVERING
            self._record("arrived_at_merchant", order.id)
            return

        completion_tick = int(globalvar.get_value("current_tick", 0))
        order.complete(completion_tick)
        self._record("delivered_to_customer", order.id)
        self.current_order = None
        next_order = self._next_queued()
        if next_order is not None:
            self._accept(next_order)
        else:
            self.state = STATE_IDLE
            self.special_case = False

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
        }

    def _accept(self, order: Order) -> None:
        """Start serving an order: move to the picking-up state.

        Args:
            order: The queued order to accept.
        """
        self.current_order = order
        order.status = STATUS_PICKING_UP
        self.state = STATE_PICKING_UP
        self._record("accepted_order", order.id)

    def _next_queued(self) -> Optional[Order]:
        """Return the first order handed to this rider and not yet accepted."""
        for order in self.orders:
            if order.status in _QUEUED_STATUSES:
                return order
        return None

    def _record(self, event: str, order_id: Optional[int]) -> dict[str, Any]:
        """Append an event entry to the rider log.

        Args:
            event: Event name, e.g. "accepted_order".
            order_id: Related order id, or None for spawn events.

        Returns:
            The created log entry.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": int(globalvar.get_value("current_tick", 0)),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug(
            "tick=%s rider=%s event=%s order=%s pos=(%s,%s)",
            entry["tick"], self.rider_id, event, order_id, self.x, self.y,
        )
        return entry
