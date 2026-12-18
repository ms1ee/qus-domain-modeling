"""Rider model: state transitions, movement and event logging.

Rider states:
    0 = idle, 1 = picking up (en route to restaurant),
    2 = delivering (en route to customer).

Every state change is recorded in ``Rider.log`` as a dict with the keys
``event`` and ``order_id`` (plus tick and location details).
"""

import logging
from typing import Any, Dict, Iterable, List, Optional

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

DEFAULT_SPEED = 10
MOVE_UNITS_PER_TICK = 20
START_X = 400
START_Y = 400

_planner = PathPlanner()


class Point(tuple):
    """An (x, y) coordinate pair that also compares equal to a list of two values."""

    def __eq__(self, other: object) -> bool:
        if isinstance(other, list):
            other = tuple(other)
        return tuple.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    def __hash__(self) -> int:
        return tuple.__hash__(self)


class _OrderList(list):
    """List of orders that notifies its owner rider when an order is appended."""

    def __init__(self, owner: "Rider", items: Iterable[Any] = ()) -> None:
        super().__init__()
        self._owner = owner
        for item in items:
            super().append(item)

    def append(self, order: Any) -> None:
        """Append an order and notify the owner rider."""
        super().append(order)
        self._owner._on_order_added(order)


class Rider:
    """A delivery rider that moves on the street grid and serves orders."""

    def __init__(self, rider_id: int, x: int = START_X, y: int = START_Y,
                 speed: int = DEFAULT_SPEED) -> None:
        """Create a rider and log its spawn event.

        Args:
            rider_id: Unique rider identifier.
            x: Initial x coordinate (default 400, a street intersection).
            y: Initial y coordinate (default 400).
            speed: Speed attribute in units per tick (default 10).
        """
        self.rider_id = rider_id
        self.x = x
        self.y = y
        self.speed = speed
        self.state = STATE_IDLE
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._orders: _OrderList = _OrderList(self)
        self._record("spawn", None)

    # ------------------------------------------------------------ orders list
    @property
    def orders(self) -> _OrderList:
        """List of orders assigned to this rider (includes completed history)."""
        return self._orders

    @orders.setter
    def orders(self, value: Iterable[Any]) -> None:
        """Replace the order list; existing orders are kept notify-enabled."""
        self._orders = _OrderList(self, value)
        self.sync_state()

    # ------------------------------------------------------------ properties
    @property
    def location(self) -> Point:
        """Return the current (x, y) position."""
        return Point((self.x, self.y))

    @property
    def position(self) -> Point:
        """Return the current (x, y) position (alias of ``location``)."""
        return Point((self.x, self.y))

    @property
    def pos(self) -> Point:
        """Return the current (x, y) position (alias of ``location``)."""
        return Point((self.x, self.y))

    @property
    def coordinates(self) -> Point:
        """Return the current (x, y) position (alias of ``location``)."""
        return Point((self.x, self.y))

    @property
    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    # ------------------------------------------------------------- helpers
    def active_orders(self) -> List[Any]:
        """Return orders that have not been completed yet."""
        return [o for o in self.orders if o.status != "completed"]

    def active_order_count(self) -> int:
        """Return the number of orders not yet completed."""
        return len(self.active_orders())

    def current_order(self) -> Optional[Any]:
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def _now(self) -> int:
        """Return the current simulation tick."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status record to the rider's log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    # --------------------------------------------------------- order handling
    def _on_order_added(self, order: Any) -> None:
        """React to an order being assigned to this rider.

        The order is marked as assigned to this rider. An idle rider moves to
        the picking-up state and the acceptance is logged.
        """
        if getattr(order, "status", None) == "pending" and hasattr(order, "assign_to"):
            order.assign_to(self.rider_id)
        if self.state == STATE_IDLE and getattr(order, "status", None) != "completed":
            self.state = STATE_PICKING_UP
        self._record("accepted_order", getattr(order, "id", None))

    def accept_order(self, order: Any) -> None:
        """Accept an order by appending it to ``orders``.

        Args:
            order: The Order to accept.
        """
        if order not in self.orders:
            self.orders.append(order)

    def sync_state(self) -> None:
        """Repair state consistency between ``state`` and active orders.

        An idle rider with an active order starts picking up; a busy rider
        without active orders becomes idle.
        """
        order = self.current_order()
        if order is None:
            if self.state != STATE_IDLE:
                logger.warning("Rider %s had no orders; resetting to idle",
                               self.rider_id)
                self.state = STATE_IDLE
            return
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            self._record("accepted_order", order.id)
        if self.state == STATE_PICKING_UP and order.status == "assigned":
            order.status = "picking_up"

    def _arrive(self, order: Any) -> None:
        """Handle arrival at the current target (restaurant or customer)."""
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            order.complete(self._now())
            self._record("delivered_to_customer", order.id)
            next_order = self.current_order()
            if next_order is not None:
                self.state = STATE_PICKING_UP
                next_order.status = "picking_up"
            else:
                self.state = STATE_IDLE

    # ----------------------------------------------------------------- movement
    def move(self) -> None:
        """Advance the rider by one tick.

        The rider first syncs its state with its orders, then moves up to
        ``MOVE_UNITS_PER_TICK`` unit steps (the PRD's fixed 20 units/tick)
        toward the current target (restaurant while picking up, customer while
        delivering). Arrival triggers the corresponding state transition and
        log entry.
        """
        self.sync_state()
        order = self.current_order()
        if order is None:
            return

        target = order.res_pos if self.state == STATE_PICKING_UP else order.cus_pos
        budget = MOVE_UNITS_PER_TICK
        while budget > 0 and (self.x, self.y) != tuple(target):
            self.x, self.y, self.special_case = _planner.next_step(
                self.x, self.y, target[0], target[1])
            budget -= 1

        if (self.x, self.y) == tuple(target):
            self._arrive(order)

    # ------------------------------------------------------------- serialising
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [o.to_dict() for o in self.orders],
            "log": list(self.log),
        }
