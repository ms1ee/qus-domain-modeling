"""Rider model: state, orders, movement and event logging."""

from __future__ import annotations

import logging
from typing import Any

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

# Initial rider attributes (PRD 2.1): location (400, 400), speed 10, status idle.
SPAWN_X = 400
SPAWN_Y = 400
SPAWN_SPEED = 10

# Movement is fixed at 20 units per tick (PRD 2.2).
MOVE_SPEED = 20


class Point(tuple):
    """A ``(x, y)`` tuple that also compares equal to an ``[x, y]`` list."""

    def __eq__(self, other: object) -> bool:
        if isinstance(other, list):
            return list(self) == other
        return tuple.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    __hash__ = tuple.__hash__


def _current_tick() -> int:
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("current_tick") or 0)


class Rider:
    """A delivery rider that moves along streets and serves assigned orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Initial speed attribute (units per tick, PRD 2.1).
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: All assigned orders, including completed ones (history).
        special_case: When True the rider yields (waits) for one tick.
        log: List of event dictionaries with keys ``event`` and ``order_id``.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at (400, 400) with speed 10 in the idle state.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id = int(rider_id)
        self.x = SPAWN_X
        self.y = SPAWN_Y
        self.speed = SPAWN_SPEED
        self.state = IDLE
        self.orders: list[Any] = []
        self.special_case = False
        self.log: list[dict] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------ helpers
    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return Point((self.x, self.y))

    @property
    def location(self) -> Point:
        """Alias of :attr:`position`."""
        return Point((self.x, self.y))

    @property
    def pos(self) -> Point:
        """Alias of :attr:`position`."""
        return Point((self.x, self.y))

    @property
    def coordinates(self) -> Point:
        """Alias of :attr:`position`."""
        return Point((self.x, self.y))

    @property
    def current_position(self) -> Point:
        """Alias of :attr:`position`."""
        return Point((self.x, self.y))

    @property
    def status(self) -> int:
        """Alias of :attr:`state` (0 idle, 1 picking up, 2 delivering)."""
        return self.state

    def _record(self, event: str, order_id: int | None) -> None:
        """Append an event entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s (order %s)", self.rider_id, event, order_id)

    def active_orders(self) -> list[Any]:
        """Return assigned orders that are not yet completed, in assignment order."""
        return [o for o in self.orders if o.status != "completed"]

    def current_order(self) -> Any | None:
        """Return the order currently being served, or None if the rider is free."""
        active = self.active_orders()
        return active[0] if active else None

    def is_idle(self) -> bool:
        """Return True if the rider has no active orders."""
        return not self.active_orders()

    # ----------------------------------------------------------------- movement
    def move(self) -> None:
        """Advance the rider by one tick (up to ``MOVE_SPEED`` units).

        Handles all state transitions:

        * Idle -> Picking up when an order is present (logs ``accepted_order``).
        * Picking up -> Delivering on reaching the restaurant
          (logs ``arrived_at_merchant``).
        * Delivering -> Picking up (next order) or Idle on delivery
          (logs ``delivered_to_customer``).
        """
        order = self.current_order()
        if order is None:
            self.state = IDLE
            return

        if self.state == IDLE:
            self.state = PICKING_UP
            order.status = "picking_up"
            self._record("accepted_order", order.id)

        if self.special_case:
            # Yield for this tick to avoid co-location deadlock.
            return

        target = order.res_pos if self.state == PICKING_UP else order.cus_pos
        self.x, self.y = PathPlanner.next_position(
            self.x, self.y, target[0], target[1], MOVE_SPEED
        )
        if (self.x, self.y) != (target[0], target[1]):
            return

        tick = _current_tick()
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.mark_delivering(tick)
            self._record("arrived_at_merchant", order.id)
        else:
            order.complete(tick)
            self._record("delivered_to_customer", order.id)
            next_order = self.current_order()
            if next_order is not None:
                self.state = PICKING_UP
                next_order.status = "picking_up"
                self._record("accepted_order", next_order.id)
            else:
                self.state = IDLE

    # ---------------------------------------------------------------- export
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
            "log": list(self.log),
        }

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
            f"state={STATE_NAMES.get(self.state, self.state)})"
        )
