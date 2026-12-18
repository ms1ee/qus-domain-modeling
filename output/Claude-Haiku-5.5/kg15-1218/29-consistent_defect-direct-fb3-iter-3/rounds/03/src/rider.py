"""Rider model: movement, state machine, and delivery history log.

Rider states:
    0 = IDLE        - no active orders, available for assignment.
    1 = PICKING_UP  - en route to the restaurant of the current order.
    2 = DELIVERING  - en route to the customer of the current order.

An order is assigned to a rider by appending it to ``rider.orders``.  All
state transitions and their log entries happen inside ``move()``: on the
first tick that sees a newly assigned order the rider logs
``accepted_order`` (and an idle rider starts picking up); arrival at the
restaurant logs ``arrived_at_merchant``; delivery logs
``delivered_to_customer``.
"""

import logging
from typing import Any, Dict, Iterable, List, Optional, Set, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Initial attributes of a newly recruited rider (PRD 2.1): speed 10 units/tick.
DEFAULT_SPEED = 10
START_X = 400
START_Y = 400
MAX_WAIT_TICKS = 3

Point = Tuple[int, int]


def _now() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("tick", 0) or 0)


class Rider:
    """A delivery rider that moves along streets and serves orders in FIFO order.

    Attributes:
        rider_id: Unique identifier.
        x: Current horizontal coordinate.
        y: Current vertical coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0, 1 or 2).
        orders: All orders ever assigned to this rider (history included).
        special_case: True while the rider is waiting for a path conflict.
        log: Chronological list of event dictionaries.
    """

    def __init__(
        self,
        rider_id: int,
        x: int = START_X,
        y: int = START_Y,
        speed: int = DEFAULT_SPEED,
    ) -> None:
        """Create a rider and record its ``spawn`` event.

        Args:
            rider_id: Unique identifier.
            x: Initial horizontal coordinate (default 400, on a street).
            y: Initial vertical coordinate (default 400, on a street).
            speed: Movement speed in units per tick (default 10).
        """
        self.rider_id = rider_id
        self.x = x
        self.y = y
        self.speed = speed
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.wait_ticks = 0
        self._accepted_ids: Set[int] = set()
        self.log_event("spawn", None)

    @property
    def id(self) -> int:
        """Alias of ``rider_id``."""
        return self.rider_id

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def location(self) -> Point:
        """Alias of ``position``."""
        return self.position

    @property
    def status(self) -> int:
        """Alias of ``state``."""
        return self.state

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self) -> List[Any]:
        """Return orders that are assigned but not yet completed."""
        return [o for o in self.orders if o.status != "completed"]

    def current_order(self) -> Optional[Any]:
        """Return the order being served now (FIFO), or None."""
        active = self.active_orders()
        return active[0] if active else None

    def log_event(self, event: str, order_id: Optional[int]) -> Dict[str, Any]:
        """Append an event entry to the rider's log.

        Args:
            event: One of ``spawn``, ``accepted_order``,
                ``arrived_at_merchant``, ``delivered_to_customer``.
            order_id: Related order id, or None for ``spawn``.

        Returns:
            The created log entry.
        """
        tick = _now()
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": tick,
            "time": tick,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        return entry

    def accept_order(self, order: Any) -> None:
        """Assign an order by appending it to ``orders``.

        The acceptance itself (state change and log entry) is processed by
        the next call to ``move()``.

        Args:
            order: The Order being assigned.
        """
        self.orders.append(order)

    def _process_new_orders(self) -> None:
        """Register newly assigned orders: state transition and log entry."""
        for order in self.active_orders():
            if order.id in self._accepted_ids:
                continue
            self._accepted_ids.add(order.id)
            if self.state == IDLE:
                self.state = PICKING_UP
            self.log_event("accepted_order", order.id)

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles state transitions and their log entries:
          * Newly assigned order -> idle rider switches to picking up.
          * Picking up -> delivering on arrival at the restaurant.
          * Delivering -> picking up (or idle) on delivery to the customer.
        Also resolves simple path conflicts by waiting a bounded number of
        ticks when the next position is occupied by another rider.
        """
        self._process_new_orders()

        order = self.current_order()
        if order is None:
            self.state = IDLE
            self.special_case = False
            self.wait_ticks = 0
            return

        if order.picked_up:
            target = order.customer
            self.state = DELIVERING
        else:
            target = order.restaurant
            self.state = PICKING_UP

        if self.position != target:
            nx, ny = PathPlanner.next_position(
                self.x, self.y, target[0], target[1], self.speed
            )
            if self._is_blocked(nx, ny) and self.wait_ticks < MAX_WAIT_TICKS:
                self.wait_ticks += 1
                self.special_case = True
                logger.debug("Rider #%s waiting for path to clear", self.rider_id)
                return
            self.wait_ticks = 0
            self.special_case = False
            self.x, self.y = nx, ny

        if self.position == target:
            self._on_arrival(order)

    def _on_arrival(self, order: Any) -> None:
        """Handle arrival at the restaurant or customer of ``order``."""
        if not order.picked_up:
            order.picked_up = True
            self.state = DELIVERING
            self.log_event("arrived_at_merchant", order.id)
        else:
            order.complete(_now())
            self.log_event("delivered_to_customer", order.id)
            self.state = PICKING_UP if self.active_orders() else IDLE

    def _is_blocked(self, nx: int, ny: int) -> bool:
        """Return True if another rider already occupies ``(nx, ny)``."""
        riders = globalvar.get_value("riders") or []
        return any(
            r is not self and (r.x, r.y) == (nx, ny) for r in riders
        )

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
            "log": self.log,
        }

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
            f"state={self.state_name})"
        )
