"""Rider model: state machine, orders and movement along streets."""

import logging
from typing import Any, Dict, List, Optional, Sequence, Tuple

import config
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

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


class Point(tuple):
    """An ``(x, y)`` coordinate pair that also compares equal to a list.

    Behaves exactly like a 2-tuple (hashable, indexable, unpackable) but
    equality with a two-element list holding the same values is also True.
    """

    __slots__ = ()

    def __new__(cls, x: int, y: int) -> "Point":
        """Create the point from its two coordinates."""
        return super().__new__(cls, (int(x), int(y)))

    def __eq__(self, other: object) -> bool:
        """Compare with tuples or two-element lists."""
        if isinstance(other, list):
            return len(other) == 2 and list(self) == other
        return tuple.__eq__(self, other)

    def __ne__(self, other: object) -> bool:
        """Inverse of :meth:`__eq__`."""
        return not self.__eq__(other)

    __hash__ = tuple.__hash__


class Rider:
    """A delivery rider that moves on the street grid.

    State transitions:
        Idle (0) -> Picking Up (1) when an assigned order is accepted.
        Picking Up (1) -> Delivering (2) on reaching the restaurant.
        Delivering (2) -> Idle (0) on delivering the order to the customer.

    Orders are assigned by appending them to ``orders``; an order appended
    without going through ``Order.assign_to`` is adopted on acceptance.

    Attributes:
        rider_id: Unique rider identifier.
        x, y: Current coordinates (also exposed as ``location``, ``pos``,
            ``position``, ``coords`` and ``coordinates``).
        speed: Movement speed in units per tick.
        state: One of STATE_IDLE, STATE_PICKING_UP, STATE_DELIVERING.
        orders: Assigned orders, including completed ones as history.
        special_case: True while moving straight toward a target that is
            directly above or below the rider.
        log: Event entries with keys "event", "order_id", "time", "x",
            "y" and "state".
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the initial road position.

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id: int = int(rider_id)
        self.x: int = config.RIDER_START_X
        self.y: int = config.RIDER_START_Y
        self.speed: int = config.RIDER_SPEED
        self.state: int = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._record("spawn")

    # ------------------------------------------------------------------
    # Location accessors
    # ------------------------------------------------------------------
    @property
    def location(self) -> Point:
        """Current location as a ``Point`` (tuple comparable to lists)."""
        return Point(self.x, self.y)

    @location.setter
    def location(self, value: Sequence[int]) -> None:
        """Set the location from a two-item sequence."""
        self.x, self.y = int(value[0]), int(value[1])

    @property
    def pos(self) -> Point:
        """Alias of :attr:`location`."""
        return self.location

    @pos.setter
    def pos(self, value: Sequence[int]) -> None:
        """Alias setter for :attr:`location`."""
        self.location = value

    @property
    def position(self) -> Point:
        """Alias of :attr:`location`."""
        return self.location

    @position.setter
    def position(self, value: Sequence[int]) -> None:
        """Alias setter for :attr:`location`."""
        self.location = value

    @property
    def coords(self) -> Point:
        """Alias of :attr:`location`."""
        return self.location

    @coords.setter
    def coords(self, value: Sequence[int]) -> None:
        """Alias setter for :attr:`location`."""
        self.location = value

    @property
    def coordinates(self) -> Point:
        """Alias of :attr:`location`."""
        return self.location

    @coordinates.setter
    def coordinates(self, value: Sequence[int]) -> None:
        """Alias setter for :attr:`location`."""
        self.location = value

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    def _now(self) -> int:
        """Return the current simulated tick."""
        return globalvar.get_value("time", 0)

    def _record(self, event: str, order_id: Optional[int] = None) -> None:
        """Append a status-change entry to the rider's log.

        Args:
            event: Event name such as "accepted_order".
            order_id: Related order ID, if any.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider %s %s order=%s", self.rider_id, event, order_id)

    def active_orders(self) -> List[Order]:
        """Return orders given to this rider that are not yet completed."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def is_idle(self) -> bool:
        """Return True if the rider is free to take a new order."""
        return self.state == STATE_IDLE and not self.active_orders()

    def _in_progress_order(self) -> Optional[Order]:
        """Return the order currently being picked up or delivered."""
        for order in self.orders:
            if order.status in (STATUS_PICKING_UP, STATUS_DELIVERING):
                return order
        return None

    def _accept_next_order(self) -> bool:
        """Accept the earliest queued order and start picking it up.

        Orders appended directly to ``orders`` (still pending) are adopted
        as assigned to this rider.

        Returns:
            True if an order was accepted.
        """
        for order in self.orders:
            if order.status in (STATUS_PENDING, STATUS_ASSIGNED):
                if order.status == STATUS_PENDING:
                    order.rider_id = self.rider_id
                    order.assigned_tick = self._now()
                    order.status = STATUS_ASSIGNED
                order.status = STATUS_PICKING_UP
                self.state = STATE_PICKING_UP
                self._record("accepted_order", order.id)
                return True
        return False

    @staticmethod
    def _target_of(order: Order) -> Tuple[int, int]:
        """Return the current destination for an order."""
        if order.status == STATUS_PICKING_UP:
            return order.res_pos
        return order.cus_pos

    def _arrive(self, order: Order) -> None:
        """Handle arrival at the current destination of an order.

        Args:
            order: The in-progress order whose destination was reached.
        """
        if order.status == STATUS_PICKING_UP:
            order.status = STATUS_DELIVERING
            self.state = STATE_DELIVERING
            self._record("arrived_at_merchant", order.id)
        else:
            order.complete(self._now())
            self.state = STATE_IDLE
            self.special_case = False
            self._record("delivered_to_customer", order.id)

    # ------------------------------------------------------------------
    # Public behaviour
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles order acceptance from the idle state, arrival at the
        restaurant and customer, and movement along streets. Arrival
        consumes the remainder of the tick.
        """
        if self.state == STATE_IDLE:
            self._accept_next_order()

        order = self._in_progress_order()
        if order is None:
            self.state = STATE_IDLE
            return

        self.state = (STATE_PICKING_UP
                      if order.status == STATUS_PICKING_UP
                      else STATE_DELIVERING)
        tx, ty = self._target_of(order)
        if (self.x, self.y) == (tx, ty):
            self._arrive(order)
            return

        self.special_case = self.x == tx
        self.x, self.y = PathPlanner.next_position(
            self.x, self.y, tx, ty, self.speed
        )
        if (self.x, self.y) == (tx, ty):
            self._arrive(order)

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
