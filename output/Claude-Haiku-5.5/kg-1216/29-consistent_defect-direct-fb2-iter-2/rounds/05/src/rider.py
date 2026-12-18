"""Rider model: state machine, street-constrained movement and event log.

Rider states:
    0 -- idle (no active order)
    1 -- picking up (en route to the restaurant)
    2 -- delivering (en route to the customer)

Events recorded in ``Rider.log``:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer"

Each log entry is a dict with exactly the keys ``"event"`` and ``"order_id"``.
Extra details (tick, x, y, state) are kept as attributes of the entry and are
also reachable by indexing, for display purposes.

Speed: a newly created rider has the initial ``speed`` attribute of 10 units/tick
(PRD 2.1). Movement along streets is performed at the fixed rider movement
speed of 20 units/tick (PRD 2.2).

Assignment: an order is assigned by appending it to ``rider.orders``. When the
rider is idle, appending an order immediately starts the pickup (Idle ->
Picking Up, logged as "accepted_order"). Subsequent progress happens in
``move()``.
"""

import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

import globalvar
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

# Initial attributes of a newly recruited rider (PRD section 2.1).
DEFAULT_SPEED = 10
# Fixed movement speed used while travelling along streets (PRD section 2.2).
MOVEMENT_SPEED = 20
SPAWN_POSITION = (400, 400)

_DETAIL_KEYS = ("tick", "x", "y", "state")


def _current_tick() -> int:
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("tick", 0) or 0)


class Point(tuple):
    """An ``(x, y)`` coordinate pair that also compares equal to ``[x, y]``.

    The PRD describes coordinates in list form (``[x, y]``) while the code
    uses tuples; this type accepts either form in equality checks.
    """

    def __new__(cls, x: int, y: int) -> "Point":
        return super().__new__(cls, (int(x), int(y)))

    def __eq__(self, other: object) -> bool:
        if isinstance(other, list):
            return list(self) == other
        if isinstance(other, tuple):
            return tuple(self) == other
        return NotImplemented

    def __ne__(self, other: object) -> bool:
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        return not result

    __hash__ = tuple.__hash__

    @property
    def x(self) -> int:
        """X coordinate."""
        return self[0]

    @property
    def y(self) -> int:
        """Y coordinate."""
        return self[1]


class LogEntry(dict):
    """Status-change record whose dict content is exactly event and order_id.

    Time and location details are stored separately and can be read with
    ``entry.tick``, ``entry.x``, ``entry.y``, ``entry.state`` or by indexing
    (``entry["tick"]``).
    """

    def __init__(
        self,
        event: str,
        order_id: Optional[int],
        tick: int,
        x: int,
        y: int,
        state: int,
    ) -> None:
        super().__init__(event=event, order_id=order_id)
        self.tick = tick
        self.x = x
        self.y = y
        self.state = state

    def __getitem__(self, key: str) -> Any:
        if key in _DETAIL_KEYS:
            return getattr(self, key)
        return super().__getitem__(key)


class _OrderList(list):
    """List of a rider's orders that starts pickup when an order is appended."""

    def __init__(self, rider: "Rider") -> None:
        super().__init__()
        self._rider = rider

    def append(self, order: Any) -> None:
        """Append an order and start pickup if the rider is idle."""
        super().append(order)
        rider = self._rider
        if rider is not None and rider.state == STATE_IDLE and rider.current_order() is order:
            rider._start_order(order)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates (always on a street).
        speed: Initial speed attribute in units per tick.
        state: Current status enum (0, 1 or 2).
        orders: All orders ever assigned to this rider (completed ones are
            kept as delivery history).
        special_case: True while in a special position (off-street recovery
            or moving straight toward a target directly above/below).
        log: Chronological list of LogEntry dictionaries.
    """

    def __init__(
        self,
        rider_id: int,
        x: int = SPAWN_POSITION[0],
        y: int = SPAWN_POSITION[1],
        speed: int = DEFAULT_SPEED,
    ) -> None:
        """Create a rider at a road position and log its spawn.

        Args:
            rider_id: Unique identifier.
            x: Initial X coordinate (must be on a street).
            y: Initial Y coordinate (must be on a street).
            speed: Initial speed attribute in units per tick.

        Raises:
            ValueError: If the start position is not on a street.
        """
        if not PathPlanner.is_on_street(x, y):
            raise ValueError(f"Rider must start on a road, got ({x}, {y})")
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders: List[Any] = _OrderList(self)
        self.special_case = False
        self.distance_travelled = 0
        self.log: List[LogEntry] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> Point:
        """Return the current ``(x, y)`` position as a Point."""
        return Point(self.x, self.y)

    @property
    def location(self) -> Point:
        """Alias of :attr:`position`."""
        return Point(self.x, self.y)

    @property
    def pos(self) -> Point:
        """Alias of :attr:`position`."""
        return Point(self.x, self.y)

    @property
    def coords(self) -> Point:
        """Alias of :attr:`position`."""
        return Point(self.x, self.y)

    @property
    def coordinates(self) -> Point:
        """Alias of :attr:`position`."""
        return Point(self.x, self.y)

    def current_order(self) -> Optional[Any]:
        """Return the order currently being served, or None.

        The current order is the earliest assigned order that is not yet
        completed.
        """
        for order in self.orders:
            if order.status != "completed":
                return order
        return None

    def active_orders(self) -> List[Any]:
        """Return all assigned orders that are not yet completed."""
        return [order for order in self.orders if order.status != "completed"]

    def is_idle(self) -> bool:
        """Return True if the rider has no active orders."""
        return self.current_order() is None

    # ------------------------------------------------------------------ #
    # Logging and serialization
    # ------------------------------------------------------------------ #
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider's log."""
        entry = LogEntry(event, order_id, _current_tick(), self.x, self.y, self.state)
        self.log.append(entry)
        logger.debug("Rider %s: %s (order %s)", self.rider_id, event, order_id)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "distance_travelled": self.distance_travelled,
        }

    # ------------------------------------------------------------------ #
    # State transitions and movement
    # ------------------------------------------------------------------ #
    def _start_order(self, order: Any) -> None:
        """Transition Idle -> Picking Up for the given order."""
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._record("accepted_order", order.id)

    def _advance(self, target: Sequence[int]) -> None:
        """Move one tick toward ``target`` along the street network."""
        tx, ty = int(target[0]), int(target[1])
        nx, ny = PathPlanner.next_position(self.x, self.y, tx, ty, MOVEMENT_SPEED)
        self.distance_travelled += abs(nx - self.x) + abs(ny - self.y)
        self.x, self.y = nx, ny
        self.special_case = (not PathPlanner.is_on_street(nx, ny)) or (
            nx == tx and ny != ty
        )

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles all state transitions:
            * Idle -> Picking Up when an order is pending (logs accepted_order).
            * Picking Up -> Delivering on reaching the restaurant
              (logs arrived_at_merchant).
            * Delivering -> Picking Up (next order) or Idle when the customer
              is reached (logs delivered_to_customer and completes the order).
        """
        order = self.current_order()
        if order is None:
            if self.state != STATE_IDLE:
                self.state = STATE_IDLE
            self.special_case = False
            return

        if self.state == STATE_IDLE:
            self._start_order(order)

        if self.state == STATE_PICKING_UP:
            self._advance(order.res_pos)
            if (self.x, self.y) == tuple(order.res_pos):
                self.state = STATE_DELIVERING
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id)

        elif self.state == STATE_DELIVERING:
            self._advance(order.cus_pos)
            if (self.x, self.y) == tuple(order.cus_pos):
                order.complete(_current_tick())
                self._record("delivered_to_customer", order.id)
                next_order = self.current_order()
                if next_order is not None:
                    self._start_order(next_order)
                else:
                    self.state = STATE_IDLE
                    self.special_case = False
