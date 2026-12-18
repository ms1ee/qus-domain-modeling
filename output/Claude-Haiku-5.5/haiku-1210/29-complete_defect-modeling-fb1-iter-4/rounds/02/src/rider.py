"""Rider entity: state machine, route following, and event logging.

Rider states:
    0 - idle: available for new orders.
    1 - picking up: driving to the restaurant.
    2 - delivering: driving to the customer.

Orders are assigned by appending them to ``rider.orders``. The first call to
``move()`` after assignment starts the pickup and logs ``accepted_order``.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Tuple

import globalvar
from config import CELL_SIZE, DEFAULT_RIDER_SPEED, GRID_SIZE, MAX_WAIT_TICKS
from path_planner import PathPlanner, manhattan

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

_INTERSECTIONS_PER_ROW = GRID_SIZE + 1
_planner = PathPlanner()


def _spawn_position(rider_id: int) -> Tuple[int, int]:
    """Return a street intersection used as the spawn point for a rider."""
    index = (rider_id - 1) % (_INTERSECTIONS_PER_ROW ** 2)
    return ((index % _INTERSECTIONS_PER_ROW) * CELL_SIZE,
            (index // _INTERSECTIONS_PER_ROW) * CELL_SIZE)


def _current_tick() -> int:
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("current_tick"))


def _riders_list() -> List[Any]:
    """Return the global rider list, or an empty list if it is not set."""
    try:
        return globalvar.get_value("riders")
    except KeyError:
        return []


class Rider:
    """A delivery rider that moves on the grid and serves orders in FIFO order.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: Assigned orders; the first one is the active order.
        special_case: True when the rider is directly above/below its target
            or is yielding to another rider.
        path: Remaining waypoints for the current leg.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int, speed: int = DEFAULT_RIDER_SPEED) -> None:
        """Create an idle rider at a street intersection.

        Args:
            rider_id: Unique identifier.
            speed: Movement speed in units per tick.
        """
        self.rider_id: int = int(rider_id)
        self.x, self.y = _spawn_position(self.rider_id)
        self.speed: int = int(speed)
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.path: List[Tuple[int, int]] = []
        self.log: List[Dict[str, Any]] = []
        self.wait_ticks: int = 0
        self._record(EVENT_SPAWN, None)

    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    def _record(self, event: str, order_id: Any) -> None:
        """Append an event entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
        }
        self.log.append(entry)
        logger.debug("Rider %d event %s order=%s", self.rider_id, event, order_id)

    def _plan_to(self, target: Tuple[int, int]) -> None:
        """Compute the route from the current position to ``target``."""
        route = _planner.plan(self.position, target, self.speed)
        self.path = list(route.waypoints)
        # Special case: target directly above/below the rider (same column)
        # or directly left/right (same row) -> straight-line movement.
        self.special_case = self.x == target[0] or self.y == target[1]

    def _blocked(self, point: Tuple[int, int]) -> bool:
        """Return True if another rider occupies ``point`` and is reachable this tick.

        Waiting is capped by MAX_WAIT_TICKS to prevent deadlock.
        """
        if manhattan(self.position, point) > self.speed:
            return False
        if self.wait_ticks >= MAX_WAIT_TICKS:
            return False
        for other in _riders_list():
            if other is not self and other.position == point:
                return True
        return False

    def _advance(self) -> bool:
        """Move up to ``speed`` units along the planned path.

        Returns:
            True if the path is exhausted (the target has been reached).
        """
        if not self.path:
            return True
        if self._blocked(self.path[0]):
            self.wait_ticks += 1
            self.special_case = True
            logger.debug("Rider %d yields at %s", self.rider_id, self.path[0])
            return False
        self.wait_ticks = 0
        remaining = self.speed
        while remaining > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx == 0 and dy == 0:
                self.path.pop(0)
                continue
            if dx != 0:
                step = min(abs(dx), remaining)
                self.x += step if dx > 0 else -step
            else:
                step = min(abs(dy), remaining)
                self.y += step if dy > 0 else -step
            remaining -= step
            if (self.x, self.y) == (tx, ty):
                self.path.pop(0)
        return not self.path

    def _start_pickup(self) -> None:
        """Transition from idle to picking up the first assigned order."""
        order = self.orders[0]
        if getattr(order, "rider_id", None) is None:
            order.assign_to(self.rider_id)
        self.state = STATE_PICKING_UP
        self._record(EVENT_ACCEPTED, order.id)
        self._plan_to(order.restaurant)

    def _arrive_at_merchant(self) -> None:
        """Handle arrival at the restaurant and head to the customer."""
        order = self.orders[0]
        self._record(EVENT_ARRIVED_MERCHANT, order.id)
        self.state = STATE_DELIVERING
        self._plan_to(order.customer)

    def _deliver(self) -> None:
        """Complete the active order and return to idle."""
        order = self.orders.pop(0)
        order.complete(_current_tick())
        self._record(EVENT_DELIVERED, order.id)
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False

    def move(self) -> None:
        """Advance the rider by one tick, applying state transitions.

        Transitions:
            idle -> picking up when an order is assigned.
            picking up -> delivering on arrival at the restaurant.
            delivering -> idle on delivery to the customer.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning("Rider %d had state %d without orders; resetting.",
                               self.rider_id, self.state)
                self.recover()
            return
        if self.state == STATE_IDLE:
            self._start_pickup()
        if self._advance():
            if self.state == STATE_PICKING_UP:
                self._arrive_at_merchant()
            elif self.state == STATE_DELIVERING:
                self._deliver()

    def recover(self) -> None:
        """Reset the rider to a consistent idle state without losing orders."""
        self.state = STATE_IDLE if not self.orders else self.state
        self.path = []
        self.wait_ticks = 0
        self.special_case = False

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
        }
