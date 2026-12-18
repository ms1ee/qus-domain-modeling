"""Rider model: state machine, movement and delivery log."""

import logging
from collections import deque
from typing import TYPE_CHECKING, Any, Deque, Dict, Iterator, List, Optional

import globalvar
from constants import (ACTIVE_ORDER_STATUSES, ORDER_ASSIGNED,
                       ORDER_DELIVERING, ORDER_PENDING, ORDER_PICKING_UP,
                       RIDER_START_X, RIDER_START_Y, STATE_DELIVERING,
                       STATE_IDLE, STATE_PICKING_UP)
from path_planner import PathPlanner

if TYPE_CHECKING:  # pragma: no cover
    from order_model import Order

logger = logging.getLogger(__name__)


class Location:
    """A map location with ``x`` and ``y`` attributes.

    Compares equal to ``(x, y)`` tuples and ``[x, y]`` lists, can be indexed
    and unpacked, and is hashable like a tuple.
    """

    __slots__ = ("x", "y")

    def __init__(self, x: int, y: int) -> None:
        self.x = int(x)
        self.y = int(y)

    def __iter__(self) -> Iterator[int]:
        yield self.x
        yield self.y

    def __len__(self) -> int:
        return 2

    def __getitem__(self, index: int) -> int:
        return (self.x, self.y)[index]

    def __eq__(self, other: Any) -> bool:
        if isinstance(other, Location):
            return (self.x, self.y) == (other.x, other.y)
        if isinstance(other, (tuple, list)) and len(other) == 2:
            return (self.x, self.y) == (other[0], other[1])
        return NotImplemented

    def __hash__(self) -> int:
        return hash((self.x, self.y))

    def __repr__(self) -> str:
        return f"Location(x={self.x}, y={self.y})"


def _current_time() -> int:
    """Return the global simulation clock."""
    return int(globalvar.get_value("current_time", 0))


class Rider:
    """A delivery rider that moves on the street grid.

    State transitions (all performed by :meth:`move`):
        IDLE (0) -> PICKING_UP (1) when an order is accepted;
        PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant;
        DELIVERING (2) -> PICKING_UP (1) when a delivery completes and another
        order is waiting, otherwise -> IDLE (0).

    Orders are assigned by appending them to ``orders``.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Distance covered per tick.
        state: Current state enum value.
        orders: All orders ever assigned (history included).
        special_case: True while on a straight (same row/column) route.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the initial location on a road.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self.x = RIDER_START_X
        self.y = RIDER_START_Y
        self.speed = int(globalvar.get_setting("rider_speed"))
        self.state = STATE_IDLE
        self.orders: List["Order"] = []
        self.special_case = False
        self.log: List[Dict[str, object]] = []
        self._path: Deque[Location] = deque()
        self._current_order: Optional["Order"] = None
        self._planner = PathPlanner()
        self._record("spawn", None)
        logger.info("Rider %d spawned at (%d, %d)",
                    self.rider_id, self.x, self.y)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def position(self) -> Location:
        """Current location as a Location(x, y)."""
        return Location(self.x, self.y)

    @property
    def location(self) -> Location:
        """Current location (alias of ``position``)."""
        return Location(self.x, self.y)

    @property
    def pos(self) -> Location:
        """Current location (alias of ``position``)."""
        return Location(self.x, self.y)

    @property
    def current_order(self) -> Optional["Order"]:
        """Order currently being picked up or delivered."""
        return self._current_order

    @property
    def path(self) -> List[Location]:
        """Remaining waypoints of the current route."""
        return list(self._path)

    def active_orders(self) -> List["Order"]:
        """Return orders that are assigned but not yet completed."""
        return [o for o in self.orders if o.status in ACTIVE_ORDER_STATUSES]

    def is_idle(self) -> bool:
        """Return True when the rider has no unfinished orders."""
        return not self.active_orders()

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        The rider spends up to ``speed`` distance units along its route.
        State transitions (accept, arrive at merchant, deliver) happen as
        soon as a route segment is finished.
        """
        if self.state == STATE_IDLE:
            next_order = self._next_waiting_order()
            if next_order is None:
                return
            self._start_pickup(next_order)

        budget = self.speed
        while True:
            self._drop_reached_waypoints()
            if self._path:
                if budget <= 0:
                    break
                used = self._step_toward(self._path[0], budget)
                budget -= used
                if self._current_order is not None:
                    self._current_order.distance += used
                continue
            if self.state == STATE_PICKING_UP:
                self._arrive_at_merchant()
            elif self.state == STATE_DELIVERING:
                self._complete_delivery()
            else:
                break

    def _step_toward(self, target, budget: int) -> int:
        """Move along the axis of the next leg by at most ``budget`` units.

        Returns:
            Distance actually moved.
        """
        tx, ty = target[0], target[1]
        dx = tx - self.x
        dy = ty - self.y
        if dx != 0:
            step = min(abs(dx), budget)
            self.x += step if dx > 0 else -step
            return step
        step = min(abs(dy), budget)
        self.y += step if dy > 0 else -step
        return step

    def _drop_reached_waypoints(self) -> None:
        """Discard waypoints that the rider already stands on."""
        while self._path and (self._path[0][0], self._path[0][1]) == (
                self.x, self.y):
            self._path.popleft()

    def _next_waiting_order(self) -> Optional["Order"]:
        """Return the earliest order that has not been started yet."""
        for order in self.orders:
            if order.status in (ORDER_PENDING, ORDER_ASSIGNED):
                return order
        return None

    def _set_route(self, target) -> None:
        """Plan a route from the current position to ``target``."""
        occupied = {(r.x, r.y) for r in globalvar.get_value("riders", [])
                    if r is not self}
        waypoints = self._planner.plan(
            (self.x, self.y), (int(target[0]), int(target[1])), occupied)
        self._path = deque(Location(p[0], p[1]) for p in waypoints)
        self.special_case = self._planner.is_straight(
            (self.x, self.y), (int(target[0]), int(target[1])))

    def _start_pickup(self, order: "Order") -> None:
        """Transition IDLE/DELIVERING -> PICKING_UP for ``order``."""
        if order not in self.orders:
            self.orders.append(order)
        if order.rider_id is None:
            order.rider_id = self.rider_id
        self._current_order = order
        self.state = STATE_PICKING_UP
        order.status = ORDER_PICKING_UP
        self._set_route(order.restaurant_pos)
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self) -> None:
        """Transition PICKING_UP -> DELIVERING on reaching the restaurant."""
        order = self._current_order
        self.state = STATE_DELIVERING
        order.status = ORDER_DELIVERING
        self._set_route(order.customer_pos)
        self._record("arrived_at_merchant", order.id)

    def _complete_delivery(self) -> None:
        """Finish the current order and move on to the next one or idle."""
        order = self._current_order
        if order is None:
            self.state = STATE_IDLE
            return
        order.complete(_current_time())
        self._record("delivered_to_customer", order.id)
        self._current_order = None
        self._path.clear()
        next_order = self._next_waiting_order()
        if next_order is not None:
            self._start_pickup(next_order)
        else:
            self.state = STATE_IDLE
            self.special_case = False

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": _current_time(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def to_dict(self) -> Dict[str, object]:
        """Serialise the rider to a JSON-compatible dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [o.id for o in self.orders],
            "log": self.log,
        }
