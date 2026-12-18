"""Rider model: state machine, grid movement and event logging."""

import logging
import random
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

DEFAULT_SPEED = 10
DEFAULT_DELIVERY_FEE = 30
MAX_BLOCKED_TICKS = 3
MAX_LOG_ENTRIES = 5000

_planner = PathPlanner(prefer_streets=True)


def current_tick() -> int:
    """Return the current simulation tick from the global store."""
    return int(globalvar.get_value("tick", 0))


def _spawn_point() -> Tuple[int, int]:
    """Return a random interior road point that is not a restaurant location.

    The point lies on an interior street (x or y is a multiple of 100 between
    100 and 700) and the other coordinate is not a multiple of 100, so the
    rider never starts on a restaurant or customer intersection.
    """
    street = random.randint(1, 7) * 100
    position = random.randint(1, 799)
    while position % 100 == 0:
        position = random.randint(1, 799)
    if random.random() < 0.5:
        return (position, street)
    return (street, position)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders. The first entry is the active order.
        special_case: True while the rider is yielding or waiting.
        log: Recorded events, each a dict with keys including "event"
            and "order_id".
        distance_travelled: Total units moved over the rider's lifetime.
        completed_count: Number of orders delivered by this rider.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a road point in the idle state.

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = _spawn_point()
        speed = globalvar.get_value("default_rider_speed", DEFAULT_SPEED)
        self.speed = int(speed) if speed else DEFAULT_SPEED
        self.state = IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.distance_travelled = 0
        self.completed_count = 0
        self._blocked_ticks = 0
        self._record("spawn", None)

    @property
    def position(self) -> Tuple[int, int]:
        """Return the current (x, y) position."""
        return (self.x, self.y)

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles idle to picking-up transitions when an order is assigned,
        travel toward the current target, and arrival at the restaurant
        (picking-up to delivering) or at the customer (order completion).
        Arrival reached during the tick is processed in the same tick.
        """
        if not self.orders:
            if self.state != IDLE:
                self.state = IDLE
                self.special_case = False
            return
        if self.state == IDLE:
            self._accept(self.orders[0])
        order = self.orders[0]
        target = order.restaurant if self.state == PICKING_UP else order.customer
        if self.position != target:
            self._travel(order, target)
        if self.position == target and self.orders and self.orders[0] is order:
            self._on_arrival(order)

    def _accept(self, order: Order) -> None:
        """Start working on an order and log the acceptance."""
        self.state = PICKING_UP
        order.status = "picking_up"
        self._record("accepted_order", order.id)

    def _on_arrival(self, order: Order) -> None:
        """Handle arrival at the current target location."""
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.status = "delivering"
            order.pickup_time = current_tick()
            self._record("arrived_at_merchant", order.id)
        else:
            self._complete_current(order)

    def _travel(self, order: Order, target: Tuple[int, int]) -> None:
        """Move up to ``speed`` unit steps toward the target.

        If the next cell is occupied by a busy rider, the rider waits and
        sets ``special_case``. After MAX_BLOCKED_TICKS waiting ticks the
        rider passes through, which prevents deadlock.
        """
        ignore_occupancy = self._blocked_ticks >= MAX_BLOCKED_TICKS
        moved = False
        for _ in range(max(1, self.speed)):
            if self.position == target:
                break
            next_x, next_y = _planner.next_step(self.x, self.y, target[0], target[1])
            if not ignore_occupancy and self._occupied(next_x, next_y):
                self.special_case = True
                self._blocked_ticks += 1
                return
            self.x, self.y = next_x, next_y
            self.distance_travelled += 1
            order.distance += 1.0
            moved = True
        if moved:
            self._blocked_ticks = 0
        self.special_case = False

    def _complete_current(self, order: Order) -> None:
        """Finish the active order, credit funds and start the next order."""
        order.complete(current_tick())
        self.orders.pop(0)
        self.completed_count += 1
        self._record("delivered_to_customer", order.id)
        fee = int(globalvar.get_value("delivery_fee", DEFAULT_DELIVERY_FEE))
        globalvar.set_value("funds", int(globalvar.get_value("funds", 0)) + fee)
        logger.info("Rider %d completed order %d", self.rider_id, order.id)
        if self.orders:
            self._accept(self.orders[0])
        else:
            self.state = IDLE
            self.special_case = False
            self._blocked_ticks = 0

    def _occupied(self, x: int, y: int) -> bool:
        """Return True if another busy rider occupies the given point."""
        for other in globalvar.get_value("riders", []):
            if other is self or other.state == IDLE:
                continue
            if other.x == x and other.y == y:
                return True
        return False

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log.

        The log is capped at MAX_LOG_ENTRIES to keep memory bounded during
        long simulations.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]
        logger.debug("Rider %d event=%s order=%s", self.rider_id, event, order_id)

    def __repr__(self) -> str:
        """Return a debugging representation."""
        return (
            f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
            f"state={STATE_NAMES.get(self.state, self.state)}, orders={len(self.orders)})"
        )
