"""Rider model: state machine, movement along streets, and event logging.

Rider state transitions (driven by ``move()``):
    Idle (0) -> Picking Up (1): when an order is assigned to the rider.
    Picking Up (1) -> Delivering (2): on arriving at the restaurant.
    Delivering (2) -> Picking Up (1) or Idle (0): on delivering to the customer.

An order is assigned to a rider by appending it to ``rider.orders``. Any order
in that list that has not yet started (status ``created`` or ``assigned``) is
picked up by the next call to ``move()``.

Order objects are updated defensively: the rider sets ``status`` directly and
only calls the optional helper methods of ``Order`` when they exist.
"""

import logging
import math
from typing import Any, Dict, List, Optional

import globalvar
from order_model import (
    STATUS_ASSIGNED,
    STATUS_COMPLETED,
    STATUS_CREATED,
    STATUS_DELIVERING,
    STATUS_PICKING_UP,
)
from path_planner import PathPlanner, Point

logger = logging.getLogger(__name__)

RIDER_SPEED = 10
SPAWN_X = 400
SPAWN_Y = 400

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

_NOT_STARTED = (STATUS_CREATED, STATUS_ASSIGNED)


class Position(tuple):
    """An ``(x, y)`` pair that also compares equal to a two-element list."""

    def __eq__(self, other: object) -> bool:
        if isinstance(other, list):
            return list(self) == other
        if isinstance(other, tuple):
            return tuple.__eq__(self, other)
        return False

    def __ne__(self, other: object) -> bool:
        return not self.__eq__(other)

    __hash__ = tuple.__hash__


def _call_if_present(obj: Any, name: str, *args: Any) -> bool:
    """Call ``obj.name(*args)`` if it exists and is callable.

    Returns:
        True when the method was found and called.
    """
    method = getattr(obj, name, None)
    if callable(method):
        method(*args)
        return True
    return False


class Rider:
    """A delivery rider that moves along streets and fulfils orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: All orders ever assigned to this rider, including history.
        special_case: True when the current leg is a straight-line or
            degenerate movement.
        log: Chronological list of event dictionaries with keys
            ``event``, ``order_id``, ``time``, ``x``, ``y`` and ``state``.
        path: Remaining waypoints of the current leg.
        current_order: Order currently being executed, or None.
        distance_travelled: Total units moved since creation.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the spawn point (400, 400), idle.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id: int = rider_id
        self.x: int = SPAWN_X
        self.y: int = SPAWN_Y
        self.speed: int = RIDER_SPEED
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self.path: List[Point] = []
        self.current_order: Optional[Any] = None
        self.distance_travelled: int = 0
        self.planner = PathPlanner()
        self._record("spawn", None)
        logger.info("Rider %s spawned at (%s, %s)", rider_id, self.x, self.y)

    @property
    def position(self) -> Position:
        """Current ``(x, y)`` position."""
        return Position((self.x, self.y))

    @property
    def location(self) -> Position:
        """Current ``(x, y)`` location (alias of ``position``)."""
        return Position((self.x, self.y))

    @property
    def pos(self) -> Position:
        """Current ``(x, y)`` position (short alias)."""
        return Position((self.x, self.y))

    @property
    def coords(self) -> Position:
        """Current ``(x, y)`` coordinates (alias)."""
        return Position((self.x, self.y))

    def get_position(self) -> Position:
        """Return the current ``(x, y)`` position."""
        return Position((self.x, self.y))

    def get_location(self) -> Position:
        """Return the current ``(x, y)`` location."""
        return Position((self.x, self.y))

    def active_orders(self) -> List[Any]:
        """Return orders that are not yet completed."""
        return [order for order in self.orders if order.status != STATUS_COMPLETED]

    def completed_orders(self) -> List[Any]:
        """Return delivered orders (delivery history)."""
        return [order for order in self.orders if order.status == STATUS_COMPLETED]

    def is_idle(self) -> bool:
        """Return True when the rider has no work at all."""
        return self.state == STATE_IDLE and not self.active_orders()

    def move(self) -> None:
        """Advance the rider by one tick.

        Starts the next assigned order if the rider is free, moves up to
        ``speed`` units along the current path, and performs any arrival
        transitions (pickup and delivery) that occur.
        """
        if self.current_order is None:
            next_order = self._next_pending_order()
            if next_order is None:
                self.state = STATE_IDLE
                self.special_case = False
                return
            self._start_order(next_order)

        self._advance()
        while self.current_order is not None and not self.path:
            self._on_arrival()

    def route_preview(self) -> List[Point]:
        """Return the full planned route for display purposes.

        The route starts at the current position, follows the remaining path of
        the active order, and then includes legs for all queued orders.
        """
        points: List[Point] = [(self.x, self.y)]
        current = (self.x, self.y)
        if self.current_order is not None and self.path:
            points.extend(self.path)
            current = self.path[-1]
        for order in self.orders:
            if order.status not in _NOT_STARTED:
                continue
            legs = self.planner.plan_multi(
                current, [order.res_pos, order.cus_pos], self
            )
            points.extend(legs)
            current = legs[-1] if legs else current
        return points

    def estimated_ticks(self) -> int:
        """Estimate the number of ticks needed to finish the planned route."""
        route = self.route_preview()
        total = PathPlanner.route_length(route[0], route[1:])
        return math.ceil(total / self.speed) if total else 0

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [getattr(order, "id", None) for order in self.orders],
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }

    def _current_tick(self) -> int:
        """Return the current simulation tick."""
        return int(globalvar.get_value("tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider's log."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "time": self._current_tick(),
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def _next_pending_order(self) -> Optional[Any]:
        """Return the earliest assigned order that has not started."""
        for order in self.orders:
            if order.status in _NOT_STARTED:
                return order
        return None

    def _assign_order(self, order: Any) -> None:
        """Mark an order as assigned to this rider."""
        if not _call_if_present(order, "assign_to", self.rider_id):
            order.rider_id = self.rider_id
            order.status = STATUS_ASSIGNED

    def _start_order(self, order: Any) -> None:
        """Begin the pickup leg for an order (idle -> picking up).

        The order is also recorded in ``self.orders`` if it is not already
        present, so that it is part of the rider's delivery history.
        """
        if order not in self.orders:
            self.orders.append(order)
        if order.status == STATUS_CREATED:
            self._assign_order(order)
        self.current_order = order
        order.status = STATUS_PICKING_UP
        self.state = STATE_PICKING_UP
        self.path = self.planner.plan((self.x, self.y), order.res_pos, self)
        self.special_case = self.planner.is_straight((self.x, self.y), order.res_pos)
        self._record("accepted_order", order.id)
        logger.info("Rider %s accepted order %s", self.rider_id, order.id)

    def _on_arrival(self) -> None:
        """Handle reaching the end of the current leg.

        On arrival at the restaurant the rider is placed exactly on the
        restaurant point and the leg to the customer is planned. On arrival at
        the customer the rider is placed on the customer point and the order is
        completed.
        """
        order = self.current_order
        if order is None:
            return
        if self.state == STATE_PICKING_UP:
            self.x, self.y = order.res_pos[0], order.res_pos[1]
            self.path = []
            self.state = STATE_DELIVERING
            order.status = STATUS_DELIVERING
            tick = self._current_tick()
            if not _call_if_present(order, "start_delivery", tick):
                order.pickup_time = tick
            self._record("arrived_at_merchant", order.id)
            self.path = self.planner.plan((self.x, self.y), order.cus_pos, self)
            self.special_case = self.planner.is_straight((self.x, self.y), order.cus_pos)
        elif self.state == STATE_DELIVERING:
            self.x, self.y = order.cus_pos[0], order.cus_pos[1]
            self.path = []
            tick = self._current_tick()
            if not _call_if_present(order, "complete", tick):
                order.complete_time = tick
            order.status = STATUS_COMPLETED
            self._record("delivered_to_customer", order.id)
            self.current_order = None
            self.special_case = False
            self.state = (
                STATE_PICKING_UP if self._next_pending_order() else STATE_IDLE
            )

    def _advance(self) -> None:
        """Move along the planned path by up to ``speed`` units."""
        budget = self.speed
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = tx, ty
                budget -= dist
                self.distance_travelled += dist
                self.path.pop(0)
            else:
                if dx != 0:
                    step = min(budget, abs(dx))
                    self.x += step if dx > 0 else -step
                else:
                    step = min(budget, abs(dy))
                    self.y += step if dy > 0 else -step
                self.distance_travelled += step
                budget = 0
