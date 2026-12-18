"""Rider model: position, state machine and movement along streets.

A rider moves one unit step per distance unit along the street network.
Each tick it advances by its speed. Orders are processed one at a time:
accepted (idle -> picking up), arrived at the merchant (picking up ->
delivering) and delivered (delivering -> idle).

An order is assigned to a rider by appending it to ``rider.orders``. Orders
with status ``created`` (appended directly) or ``assigned`` (assigned via
``Order.assign_to``) are both treated as pending and accepted on the next
tick the rider is idle.

Riders are deterministic: each rider starts at a street intersection chosen
from its ID and moves at a fixed speed, so simulation results are repeatable.
"""

import logging
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Sequence

import globalvar
from order_model import (STATUS_ASSIGNED, STATUS_CREATED,
                         STATUS_DELIVERING, STATUS_PICKING_UP)
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

DEFAULT_SPEED = 100

_PENDING_STATUSES = (STATUS_CREATED, STATUS_ASSIGNED)
_ACTIVE_STATUSES = (STATUS_PICKING_UP, STATUS_DELIVERING)


class Rider:
    """A delivery rider that moves on the street network.

    Attributes:
        rider_id: Unique rider identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Orders assigned to this rider.
        special_case: True when the rider travels straight along a street
            toward a target located directly above, below, left or right.
        log: Status change records with keys event, order_id, tick, rider_id,
            x, y and state.
        path: Remaining route points as a deque.
        target: Current route target or None.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider placed on a street intersection chosen by its ID.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        intersections = PathPlanner.intersections()
        self.x, self.y = intersections[(self.rider_id - 1) % len(intersections)]
        self.speed = DEFAULT_SPEED
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.path: Deque[tuple] = deque()
        self.target: Optional[tuple] = None
        self._record("spawn", None)

    @property
    def position(self) -> tuple:
        """Return the current position as an (x, y) tuple."""
        return (self.x, self.y)

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles order acceptance, movement, arrival at the merchant, delivery
        to the customer and consistency recovery when the rider is in a
        non-idle state without an active order.
        """
        now = globalvar.current_tick()
        if self.state == IDLE:
            pending = self._pending_order()
            if pending is not None:
                self._accept(pending, now)
        elif self._active_order() is None:
            logger.warning("Rider %d was in state %d without an active order;"
                           " resetting to idle", self.rider_id, self.state)
            self._reset_to_idle()

        if self.path:
            self._advance()

        while not self.path and self.state != IDLE:
            order = self._active_order()
            if order is None:
                self._reset_to_idle()
                break
            if self.state == PICKING_UP:
                self._arrive_at_merchant(order, now)
            else:
                self._deliver(order, now)

    def _pending_order(self) -> Optional[Any]:
        """Return the first order waiting to be picked up, if any."""
        for order in self.orders:
            if order.status in _PENDING_STATUSES:
                return order
        return None

    def _active_order(self) -> Optional[Any]:
        """Return the order currently being picked up or delivered."""
        for order in self.orders:
            if order.status in _ACTIVE_STATUSES:
                return order
        return None

    def _accept(self, order: Any, now: int) -> None:
        """Accept an assigned order and start the trip to the restaurant.

        Args:
            order: The order to accept.
            now: Current tick.
        """
        order.status = STATUS_PICKING_UP
        order.rider_id = self.rider_id
        order.accept_time = now
        self.state = PICKING_UP
        self._plan_to(order.res_access)
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self, order: Any, now: int) -> None:
        """Handle arrival at the restaurant and start delivery routing.

        Args:
            order: The order being picked up.
            now: Current tick.
        """
        self._record("arrived_at_merchant", order.id)
        order.status = STATUS_DELIVERING
        self.state = DELIVERING
        self._plan_to(order.cus_access)

    def _deliver(self, order: Any, now: int) -> None:
        """Complete delivery, release the rider and record statistics.

        Args:
            order: The order being delivered.
            now: Current tick.
        """
        self._record("delivered_to_customer", order.id)
        order.complete(now)
        if order in self.orders:
            self.orders.remove(order)
        self._reset_to_idle()

    def _plan_to(self, target: Sequence[int]) -> None:
        """Compute a route to ``target`` and store it on the rider.

        Args:
            target: Destination street point.
        """
        self.target = (int(target[0]), int(target[1]))
        self.path = deque(PathPlanner.plan(self.position, self.target))
        self.special_case = self.x == self.target[0] or self.y == self.target[1]

    def _advance(self) -> None:
        """Move along the planned route by up to ``speed`` units."""
        order = self._active_order()
        steps = min(self.speed, len(self.path))
        for _ in range(steps):
            self.x, self.y = self.path.popleft()
        if order is not None:
            order.distance += steps

    def _reset_to_idle(self) -> None:
        """Return the rider to the idle state and clear routing data."""
        self.state = IDLE
        self.path.clear()
        self.target = None
        self.special_case = False

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status change record to the rider log.

        Args:
            event: Event name, e.g. ``accepted_order``.
            order_id: Related order ID or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": globalvar.current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider %d %s order=%s at (%d,%d)",
                    self.rider_id, event, order_id, self.x, self.y)

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the rider to a JSON-compatible dictionary.

        Returns:
            Dictionary of rider attributes; orders are stored by ID.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "path": [list(p) for p in self.path],
            "target": list(self.target) if self.target else None,
            "log": self.log,
        }

    @classmethod
    def from_dict(cls, data: Dict[str, Any], orders_by_id: Dict[int, Any]) -> "Rider":
        """Rebuild a rider from serialised data.

        Args:
            data: Dictionary produced by ``to_dict``.
            orders_by_id: Mapping from order ID to Order objects.

        Returns:
            The reconstructed rider.

        Raises:
            ValueError: If required fields are missing or malformed.
        """
        try:
            obj = cls.__new__(cls)
            obj.rider_id = int(data["rider_id"])
            obj.x = int(data["x"])
            obj.y = int(data["y"])
            obj.speed = int(data["speed"])
            obj.state = int(data["state"])
            obj.special_case = bool(data.get("special_case", False))
            obj.orders = [orders_by_id[i] for i in data.get("orders", [])
                          if i in orders_by_id]
            obj.path = deque(tuple(p) for p in data.get("path", []))
            target = data.get("target")
            obj.target = tuple(target) if target else None
            obj.log = list(data.get("log", []))
        except (KeyError, TypeError) as exc:
            raise ValueError(f"Malformed rider record: {exc}") from exc
        return obj
