"""Rider model: state machine, movement and order handling.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (en route to the restaurant)
    2 - delivering (en route to the customer)

An order is assigned to a rider by appending it to ``rider.orders``. State
transitions and their log entries happen inside ``move()``, which first picks
up any newly appended orders and then advances the rider by one tick.

Movement is axis-aligned: the rider first travels horizontally toward the
target's x coordinate, then vertically toward its y coordinate, covering up to
``speed`` units per tick.

Log events recorded in ``Rider.log``:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer".
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set, Tuple

from globalvar import get_value

if TYPE_CHECKING:
    from order_model import Order

logger = logging.getLogger("dispatch.rider")

Point = Tuple[int, int]

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_RIDER_SPEED = 10
# Spawn at a street intersection (100, 100).
START_POSITION: Point = (100, 100)
MAX_WAIT_TICKS = 2


def _configured_speed() -> int:
    """Return the rider speed from the global configuration."""
    config = get_value("config") or {}
    try:
        speed = int(config.get("rider_speed", DEFAULT_RIDER_SPEED))
    except (TypeError, ValueError):
        speed = DEFAULT_RIDER_SPEED
    return max(1, speed)


def _leg_waypoints(start: Point, target: Point) -> List[Point]:
    """Build the axis-aligned path from ``start`` to ``target``.

    The path moves horizontally to the target's x coordinate and then
    vertically to its y coordinate. Duplicate points are removed.

    Args:
        start: Current position.
        target: Destination point.

    Returns:
        Ordered waypoints excluding ``start``.
    """
    candidates = [(target[0], start[1]), (target[0], target[1])]
    waypoints: List[Point] = []
    prev = start
    for point in candidates:
        if point != prev:
            waypoints.append(point)
            prev = point
    return waypoints


class Rider:
    """A delivery rider that moves toward its assigned orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (integers, 0-800).
        speed: Movement in units per tick.
        state: Current state enum (0, 1 or 2).
        orders: Assigned orders; the first one is the active order.
        special_case: True when the target lies on the same row or column.
        log: Chronological list of status-change entries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the spawn position, in the idle state.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id: int = rider_id
        self.x: int = START_POSITION[0]
        self.y: int = START_POSITION[1]
        self.speed: int = _configured_speed()
        self.state: int = STATE_IDLE
        self.orders: List["Order"] = []
        self.special_case: bool = False
        self.path: List[Point] = []
        self.wait_ticks: int = 0
        self.log: List[Dict[str, Any]] = []
        self._accepted_ids: Set[int] = set()
        self._record("spawn")

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def accept_order(self, order: "Order") -> None:
        """Assign an order to this rider.

        The order is appended to ``orders``; the acceptance is logged and the
        pickup leg is started through the same sync used by ``move()``.

        Args:
            order: The order being assigned to this rider.
        """
        order.assign_to(self.rider_id)
        self.orders.append(order)
        self._sync_assignments()
        logger.info("Rider #%s accepted order #%s", self.rider_id, order.id)

    def move(self, occupied: Optional[Set[Point]] = None) -> List["Order"]:
        """Advance the rider by one tick.

        Newly appended orders are accepted (state transition and log entry),
        then the rider moves along its path and handles arrivals.

        Args:
            occupied: Positions currently held by other riders. A rider about to
                enter one of these waypoints waits, up to ``MAX_WAIT_TICKS``
                ticks, which prevents collisions and breaks deadlocks.

        Returns:
            Orders completed (delivered) during this tick.
        """
        completed: List["Order"] = []
        self._sync_assignments()
        if self.state == STATE_IDLE:
            return completed
        if self.path:
            self._advance(occupied)
        while self.state != STATE_IDLE and not self.path:
            done = self._on_arrival()
            if done is not None:
                completed.append(done)
        return completed

    def _sync_assignments(self) -> None:
        """Accept orders appended to ``orders`` that have not been processed yet.

        For each new order: mark it assigned, log ``accepted_order``, and if the
        rider was idle start the pickup leg toward the first order.
        """
        for order in self.orders:
            if order.id in self._accepted_ids:
                continue
            self._accepted_ids.add(order.id)
            if order.rider_id != self.rider_id:
                order.assign_to(self.rider_id)
            self._record("accepted_order", order.id)
            if self.state == STATE_IDLE:
                self.state = STATE_PICKING_UP
                self._plan_leg()

    def _plan_leg(self) -> None:
        """Plan the current leg: to the restaurant or to the customer."""
        if not self.orders:
            self.path = []
            self.special_case = False
            return
        order = self.orders[0]
        target = order.restaurant_pos if self.state == STATE_PICKING_UP else order.customer_pos
        self.special_case = target[0] == self.x or target[1] == self.y
        self.path = _leg_waypoints(self.position, target)
        distance = abs(target[0] - self.x) + abs(target[1] - self.y)
        order.distance += float(distance)

    def _on_arrival(self) -> Optional["Order"]:
        """Handle reaching the end of the current leg.

        Returns:
            The completed order when a delivery finishes, otherwise None.
        """
        if self.state == STATE_PICKING_UP:
            if not self.orders:
                self.state = STATE_IDLE
                return None
            order = self.orders[0]
            order.mark_picked_up()
            self._record("arrived_at_merchant", order.id)
            self.state = STATE_DELIVERING
            self._plan_leg()
            return None

        if self.state == STATE_DELIVERING:
            if not self.orders:
                self.state = STATE_IDLE
                self.special_case = False
                return None
            order = self.orders.pop(0)
            order.complete(int(get_value("tick", 0) or 0))
            self._accepted_ids.discard(order.id)
            self._record("delivered_to_customer", order.id)
            logger.info("Rider #%s delivered order #%s", self.rider_id, order.id)
            if self.orders:
                self.state = STATE_PICKING_UP
                self._plan_leg()
            else:
                self.state = STATE_IDLE
                self.path = []
                self.special_case = False
            return order

        self.state = STATE_IDLE
        return None

    def _advance(self, occupied: Optional[Set[Point]]) -> None:
        """Move along the planned path by up to ``speed`` units.

        Movement is axis-aligned. A waypoint held by another rider is not
        entered until the wait limit is reached.
        """
        remaining = self.speed
        moved = False
        while remaining > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                self.path.pop(0)
                continue
            if dist <= remaining:
                if occupied and (tx, ty) in occupied and self.wait_ticks < MAX_WAIT_TICKS:
                    self.wait_ticks += 1
                    return
                self.x, self.y = tx, ty
                self.path.pop(0)
                remaining -= dist
                moved = True
            else:
                if dx != 0:
                    self.x += remaining if dx > 0 else -remaining
                else:
                    self.y += remaining if dy > 0 else -remaining
                remaining = 0
                moved = True
        if moved:
            self.wait_ticks = 0

    def _record(self, event: str, order_id: Optional[int] = None) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "tick": int(get_value("tick", 0) or 0),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider #%s event=%s order=%s", self.rider_id, event, order_id)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": list(self.log),
        }
