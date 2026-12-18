"""Rider model: state machine, movement along streets and event log."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import (
    STATUS_ASSIGNED,
    STATUS_COMPLETED,
    STATUS_DELIVERING,
    STATUS_PICKING_UP,
    Order,
)
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_LABELS = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

MAX_LOG_ENTRIES = 5000


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Distance covered per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Orders assigned to this rider.
        special_case: True while moving straight towards a target directly
            above or below the rider.
        log: Status-change records with keys including "event" and "order_id".
        current_order: The order currently being served, or None.
    """

    START_X = 435
    START_Y = 385
    DEFAULT_SPEED = 10

    def __init__(self, rider_id: int, speed: int = DEFAULT_SPEED) -> None:
        """Create an idle rider at the default start location.

        Args:
            rider_id: Unique identifier of the rider.
            speed: Units moved per tick (must be positive).
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        self.rider_id = int(rider_id)
        self.x = self.START_X
        self.y = self.START_Y
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.current_order: Optional[Order] = None
        self._target: Optional[Tuple[int, int]] = None
        self._path: List[Tuple[int, int]] = []
        self._record(EVENT_SPAWN, None)

    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_label(self) -> str:
        """Human-readable state name."""
        return STATE_LABELS.get(self.state, "unknown")

    def distance_to(self, x: int, y: int) -> float:
        """Return the Euclidean distance from the rider to ``(x, y)``."""
        return ((self.x - x) ** 2 + (self.y - y) ** 2) ** 0.5

    def move(self) -> List[Dict[str, Any]]:
        """Advance the rider by one tick.

        Performs, in order: accepting a newly assigned order (idle -> picking
        up), moving along the planned path, and the arrival transitions
        (picking up -> delivering on reaching the restaurant, delivering ->
        idle on reaching the customer).

        Returns:
            The log entries generated during this tick.
        """
        events: List[Dict[str, Any]] = []
        if self.state == STATE_IDLE:
            order = self._next_assigned_order()
            if order is not None:
                events.append(self._accept_order(order))
        if self._target is None:
            return events

        self._position_advance()
        if self._path:
            return events

        if self.state == STATE_PICKING_UP:
            events.append(self._arrive_at_merchant())
        elif self.state == STATE_DELIVERING:
            events.append(self._deliver_to_customer())
        return events

    def recover(self) -> None:
        """Reset the rider to a consistent idle state after an exception.

        The order that was in progress is returned to the assigned status so
        it will be accepted again on a later tick.
        """
        if self.current_order is not None and self.current_order.status != STATUS_COMPLETED:
            self.current_order.status = STATUS_ASSIGNED
        self.state = STATE_IDLE
        self.current_order = None
        self._target = None
        self._path = []
        self.special_case = False
        logger.warning("Rider #%d recovered to idle state", self.rider_id)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
        }

    def _next_assigned_order(self) -> Optional[Order]:
        """Return the first order waiting to be accepted, if any."""
        for order in self.orders:
            if order.status == STATUS_ASSIGNED:
                return order
        return None

    def _accept_order(self, order: Order) -> Dict[str, Any]:
        """Transition idle -> picking up for ``order``."""
        self.state = STATE_PICKING_UP
        self.current_order = order
        order.mark_picking_up()
        self._set_target(order.restaurant_x, order.restaurant_y)
        return self._record(EVENT_ACCEPTED, order.id)

    def _arrive_at_merchant(self) -> Dict[str, Any]:
        """Transition picking up -> delivering on reaching the restaurant."""
        order = self.current_order
        self.state = STATE_DELIVERING
        order.mark_delivering()
        self._set_target(order.customer_x, order.customer_y)
        return self._record(EVENT_ARRIVED, order.id)

    def _deliver_to_customer(self) -> Dict[str, Any]:
        """Transition delivering -> idle on reaching the customer."""
        order = self.current_order
        order.complete(int(globalvar.get_value("current_tick", 0)))
        if order in self.orders:
            self.orders.remove(order)
        self.state = STATE_IDLE
        self.current_order = None
        self._target = None
        self._path = []
        self.special_case = False
        logger.info("Order #%d delivered by rider #%d", order.id, self.rider_id)
        return self._record(EVENT_DELIVERED, order.id)

    def _set_target(self, tx: int, ty: int) -> None:
        """Set a new destination and plan the street-following path to it."""
        self._target = (tx, ty)
        self._path = PathPlanner.build_segment((self.x, self.y), (tx, ty))
        self.special_case = PathPlanner.is_directly_above_or_below((self.x, self.y), (tx, ty))

    def _position_advance(self) -> None:
        """Move up to ``speed`` units along the planned path."""
        (self.x, self.y), self._path = PathPlanner.advance(
            (self.x, self.y), self._path, self.speed
        )

    def _record(self, event: str, order_id: Optional[int]) -> Dict[str, Any]:
        """Append a status-change entry to the rider's log and return it."""
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": int(globalvar.get_value("current_tick", 0)),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]
        logger.debug("Rider #%d event %s order=%s", self.rider_id, event, order_id)
        return entry
