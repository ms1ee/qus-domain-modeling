"""Rider model: state machine, movement along streets and event log.

Rider states:
    0 = idle (available for new orders)
    1 = picking up (en route to the restaurant)
    2 = delivering (en route to the customer)

Events written to ``rider.log``:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer"
"""

import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
from order_model import STATUS_COMPLETED
from path_planner import CELL_SIZE

logger = logging.getLogger("dispatch.rider")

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
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

SPAWN_POSITION = (400, 400)
# Section 2.1 of the PRD: initial rider attributes use speed 10 units/tick.
DEFAULT_SPEED = 10  # units per tick
MAX_LOG_ENTRIES = 10000


class Point(tuple):
    """An ``(x, y)`` tuple that also compares equal to an equivalent list."""

    def __eq__(self, other: object) -> bool:
        if isinstance(other, list):
            other = tuple(other)
        return tuple.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    __hash__ = tuple.__hash__


def _as_point(x: int, y: int) -> Point:
    """Build a Point from integer coordinates."""
    return Point((int(x), int(y)))


def _current_tick() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("tick", 0) or 0)


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates (integers, 0-800).
        speed: Movement speed in units per tick.
        state: One of STATE_IDLE, STATE_PICKING_UP, STATE_DELIVERING.
        orders: All orders ever assigned (completed ones kept as history).
        special_case: True while moving in a straight line toward a target
            located directly above/below (or beside) the rider.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int, speed: int = DEFAULT_SPEED):
        """Create a rider at the spawn position in the idle state.

        Args:
            rider_id: Unique rider identifier.
            speed: Movement speed in units per tick.
        """
        self.rider_id: int = rider_id
        self.x: int = SPAWN_POSITION[0]
        self.y: int = SPAWN_POSITION[1]
        self.speed: int = int(speed)
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._record(EVENT_SPAWN, None)

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return _as_point(self.x, self.y)

    @property
    def location(self) -> Point:
        """Current ``(x, y)`` location (alias of ``position``)."""
        return _as_point(self.x, self.y)

    @property
    def pos(self) -> Point:
        """Current ``(x, y)`` position (short alias)."""
        return _as_point(self.x, self.y)

    @property
    def coordinates(self) -> Point:
        """Current ``(x, y)`` position (alias of ``position``)."""
        return _as_point(self.x, self.y)

    @property
    def status(self) -> int:
        """Rider status enum value (alias of ``state``)."""
        return self.state

    @status.setter
    def status(self, value: int) -> None:
        self.state = int(value)

    def current_order(self) -> Optional[Any]:
        """Return the first order that is not yet completed, or None."""
        for order in self.orders:
            if order.status != STATUS_COMPLETED:
                return order
        return None

    def active_order_count(self) -> int:
        """Return the number of orders not yet completed."""
        return sum(1 for o in self.orders if o.status != STATUS_COMPLETED)

    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles all state transitions and writes the matching log entries:
        idle -> picking up on order acceptance, picking up -> delivering on
        arrival at the restaurant, and delivering -> picking up (or idle) on
        delivery to the customer.
        """
        now = _current_tick()
        order = self.current_order()
        if order is None:
            self.state = STATE_IDLE
            return

        budget = self.speed
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            self._record(EVENT_ACCEPTED, order.id, now)

        if self.state == STATE_PICKING_UP:
            budget = self._travel_towards(order.res_pos, budget)
            if self.position == order.res_pos:
                self.state = STATE_DELIVERING
                order.mark_picked_up(now)
                self._record(EVENT_ARRIVED, order.id, now)

        if self.state == STATE_DELIVERING and budget > 0:
            self._travel_towards(order.cus_pos, budget)
            if self.position == order.cus_pos:
                order.mark_completed(now)
                self._record(EVENT_DELIVERED, order.id, now)
                if self.current_order() is not None:
                    self.state = STATE_PICKING_UP
                else:
                    self.state = STATE_IDLE

    def _travel_towards(self, target: Sequence[int], budget: int) -> int:
        """Move along streets toward ``target`` using up to ``budget`` units.

        Horizontal movement is used while the rider is on a horizontal street
        (y is a multiple of CELL_SIZE); otherwise vertical movement is used.

        Returns:
            The unused part of the movement budget.
        """
        tx, ty = int(target[0]), int(target[1])
        self.special_case = (
            (self.x == tx or self.y == ty) and (self.x, self.y) != (tx, ty)
        )
        while budget > 0 and (self.x, self.y) != (tx, ty):
            if self.x != tx and self.y % CELL_SIZE == 0:
                step = min(budget, abs(tx - self.x))
                self.x += step if tx > self.x else -step
            else:
                step = min(budget, abs(ty - self.y))
                if step == 0:
                    break
                self.y += step if ty > self.y else -step
            budget -= step
        return budget

    def _record(self, event: str, order_id: Optional[int],
                now: Optional[int] = None) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick() if now is None else now,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]
        logger.debug("Rider %d event %s order %s", self.rider_id, event, order_id)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [o.id for o in self.orders],
        }
