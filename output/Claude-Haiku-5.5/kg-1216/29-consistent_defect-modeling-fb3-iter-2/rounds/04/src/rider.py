"""Rider model: state machine, grid movement and delivery history."""

import logging
import math
from typing import Any, Dict, Iterator, List, Optional, Tuple

import globalvar
from order_model import Order
from path_planner import PathPlanner

LOGGER = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# PRD 2.1 "Initial Rider Attributes": speed 10 units/tick at recruitment.
DEFAULT_SPEED = 10

# PRD 2.1 "Initial Rider Attributes": location (400, 400), state 0 (idle).
SPAWN_X = 400
SPAWN_Y = 400

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

_PLANNER = PathPlanner()


class Location:
    """A point on the map with ``x`` and ``y`` attributes.

    Compares equal to a 2-element tuple ``(x, y)`` and can be unpacked
    like one, so it works both as an object and as a coordinate pair.
    """

    __slots__ = ("x", "y")

    def __init__(self, x: int, y: int) -> None:
        """Create a location.

        Args:
            x: x coordinate.
            y: y coordinate.
        """
        self.x = x
        self.y = y

    def __eq__(self, other: object) -> bool:
        if isinstance(other, Location):
            return self.x == other.x and self.y == other.y
        if isinstance(other, (tuple, list)) and len(other) == 2:
            return (self.x, self.y) == (other[0], other[1])
        return NotImplemented

    def __hash__(self) -> int:
        return hash((self.x, self.y))

    def __iter__(self) -> Iterator[int]:
        yield self.x
        yield self.y

    def __len__(self) -> int:
        return 2

    def __getitem__(self, index: int) -> int:
        return (self.x, self.y)[index]

    def __repr__(self) -> str:
        return f"Location(x={self.x}, y={self.y})"


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Units covered per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Every order ever assigned (completed orders are kept as history).
        special_case: True while moving straight toward a target directly
            above or below the rider.
        log: Chronological list of status-change dictionaries with keys
            ``event``, ``order_id``, ``tick``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the spawn point (400, 400).

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id = int(rider_id)
        self.x = SPAWN_X
        self.y = SPAWN_Y
        self.speed = DEFAULT_SPEED
        self.state = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._record(EVENT_SPAWN, None)

    @property
    def position(self) -> Tuple[int, int]:
        """Return the current position as a tuple ``(x, y)``."""
        return self.x, self.y

    @property
    def location(self) -> Location:
        """Return the current location as a Location object."""
        return Location(self.x, self.y)

    @property
    def status(self) -> int:
        """Alias of ``state``: the current status enum value (0-2)."""
        return self.state

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != Order.STATUS_COMPLETED]

    def active_order_count(self) -> int:
        """Return the number of orders not yet completed."""
        return len(self.active_orders())

    def is_idle(self) -> bool:
        """Return True if the rider has no active orders."""
        return self.active_order_count() == 0

    def current_order(self) -> Optional[Order]:
        """Return the order currently being served, or None."""
        for order in self.orders:
            if order.status in (Order.STATUS_PICKING_UP, Order.STATUS_DELIVERING):
                return order
        return None

    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def distance_to(self, x: int, y: int) -> float:
        """Return the Euclidean distance from the rider to a point."""
        return math.hypot(self.x - x, self.y - y)

    def sync_state(self) -> None:
        """Derive ``state`` and ``special_case`` from the order queue.

        Used both during normal operation and to repair state after an error.
        """
        current = self.current_order()
        if current is None:
            self.state = STATE_IDLE
            self.special_case = False
        elif current.status == Order.STATUS_PICKING_UP:
            self.state = STATE_PICKING_UP
        else:
            self.state = STATE_DELIVERING

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the transitions Idle -> Picking Up (order accepted),
        Picking Up -> Delivering (arrived at restaurant) and
        Delivering -> Picking Up / Idle (order delivered). Each transition is
        appended to ``log``.
        """
        tick = globalvar.get_value("current_tick") or 0
        events: List[Tuple[str, Optional[int]]] = []

        self._promote_next_order(events)
        current = self.current_order()
        if current is not None:
            if current.status == Order.STATUS_PICKING_UP:
                if self._advance(current.res_pos):
                    current.status = Order.STATUS_DELIVERING
                    events.append((EVENT_ARRIVED_MERCHANT, current.id))
            elif current.status == Order.STATUS_DELIVERING:
                if self._advance(current.cus_pos):
                    current.complete(tick)
                    events.append((EVENT_DELIVERED, current.id))
                    self._promote_next_order(events)
        else:
            self.special_case = False

        self.sync_state()
        for event, order_id in events:
            self._record(event, order_id)

    def _promote_next_order(self, events: List[Tuple[str, Optional[int]]]) -> None:
        """Start the next queued order if no order is currently active.

        Orders appended to ``orders`` directly (the documented assignment
        method) keep their ``pending`` status, so both ``pending`` and
        ``assigned`` orders are accepted here.

        Args:
            events: Accumulator for log events generated by the promotion.
        """
        if self.current_order() is not None:
            return
        for order in self.orders:
            if order.status in (Order.STATUS_PENDING, Order.STATUS_ASSIGNED):
                order.status = Order.STATUS_PICKING_UP
                if order.rider_id is None:
                    order.rider_id = self.rider_id
                events.append((EVENT_ACCEPTED, order.id))
                return

    def _advance(self, target: Tuple[int, int]) -> bool:
        """Move one tick toward ``target`` along the streets.

        Args:
            target: Target grid point.

        Returns:
            True if the rider has reached the target after this step.
        """
        tx, ty = target
        self.special_case = self.x == tx and self.y != ty
        nx, ny, reached = _PLANNER.next_position(self.x, self.y, tx, ty, self.speed)
        self.x, self.y = nx, ny
        return reached

    def _record(self, event: str, order_id: Optional[int]) -> Dict[str, Any]:
        """Append a status-change entry to the rider's log.

        Args:
            event: Event name.
            order_id: Related order ID, or None.

        Returns:
            The stored log entry.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": globalvar.get_value("current_tick") or 0,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        LOGGER.debug("Rider %d %s order=%s", self.rider_id, event, order_id)
        return entry
