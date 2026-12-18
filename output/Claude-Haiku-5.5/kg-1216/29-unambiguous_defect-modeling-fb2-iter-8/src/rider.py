"""Rider model: state machine, movement along streets and event logging."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional

import globalvar
from grid import Point
from order_model import Order
from path_planner import PathPlanner, manhattan

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

DEFAULT_SPEED = 10
MAX_LOG_ENTRIES = 10000

# Initial rider positions use the grid cell-center rule from the PRD
# (center_x = (grid_x // 100) * 100 + 50). A rider is located in a cell, and
# the path planner steps from the cell center onto the nearest street before
# routing along streets.
SPAWN_POINTS: List[Point] = [
    (50, 50), (150, 150), (250, 250),
    (350, 350), (450, 450), (550, 550),
    (650, 650), (750, 750), (50, 350),
]

_planner = PathPlanner()


def _current_tick() -> int:
    """Return the simulated time stored in the global variable store."""
    value = globalvar.get_value("tick", 0)
    return int(value) if value is not None else 0


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Orders are served first-in first-out. While a rider is picking up or
    delivering, its ``orders[0]`` is the active order. When one order is
    finished, the next queued order starts immediately (multi-destination
    continuation).

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders (active first).
        special_case: True when the current leg is a straight-line move.
        path: Remaining waypoints of the current leg chain.
        completed_count: Number of orders delivered by this rider.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int, speed: int = DEFAULT_SPEED,
                 start: Optional[Point] = None) -> None:
        """Create a rider at its starting location.

        Args:
            rider_id: Unique identifier.
            speed: Movement speed in units per tick.
            start: Optional spawn point; a cell center is chosen
                automatically when omitted.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("Rider speed must be positive.")
        if start is None:
            start = SPAWN_POINTS[(int(rider_id) - 1) % len(SPAWN_POINTS)]
        self.rider_id = int(rider_id)
        self.x = int(start[0])
        self.y = int(start[1])
        self.speed = int(speed)
        self.state = IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.path: List[Point] = []
        self.completed_count = 0
        self.log: List[Dict[str, Any]] = []
        self._record(EVENT_SPAWN, None, IDLE, IDLE)

    # ------------------------------------------------------------------ #
    # Read-only helpers
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def load(self) -> int:
        """Return the number of orders currently assigned to the rider."""
        return len(self.orders)

    @property
    def active_order(self) -> Optional[Order]:
        """Return the order being served, or None if there is none."""
        return self.orders[0] if self.orders else None

    @property
    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def distance_to(self, point: Point) -> int:
        """Return the Manhattan distance from the rider to ``point``."""
        return manhattan(self.position, point)

    def snapshot(self) -> Dict[str, Any]:
        """Return a serialisable summary of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
        }

    # ------------------------------------------------------------------ #
    # Assignment
    # ------------------------------------------------------------------ #
    def assign_order(self, order: Order) -> None:
        """Assign ``order`` to this rider by appending it to ``orders``."""
        order.assign_to(self.rider_id)
        self.orders.append(order)
        logger.info("Order %d assigned to rider %d.", order.id, self.rider_id)

    # ------------------------------------------------------------------ #
    # Movement and state transitions
    # ------------------------------------------------------------------ #
    def move(self) -> None:
        """Advance the rider by one tick.

        The rider travels up to ``speed`` units along streets. State changes
        happen when the rider reaches the restaurant (picking up → delivering)
        and when it reaches the customer (delivering → idle, or straight on to
        the next queued order). Any unexpected error resets the rider to a
        consistent idle state instead of stopping the simulation.
        """
        tick = _current_tick()
        try:
            if self.state == IDLE:
                if not self.orders:
                    return
                self._start_next_order(tick)
            remaining = self.speed
            while remaining > 0:
                if not self.path:
                    if not self._handle_arrival(tick):
                        break
                    continue
                remaining = self._advance(remaining)
        except Exception:  # pragma: no cover - defensive recovery
            logger.exception("Rider %d failed during move; recovering.", self.rider_id)
            self._recover()

    def _recover(self) -> None:
        """Reset movement state after an unexpected error.

        Orders are kept; the active order will be restarted from pickup.
        """
        self.state = IDLE
        self.path = []
        self.special_case = False

    def _set_path_to(self, target: Point) -> None:
        """Plan the street route from the current position to ``target``."""
        self.path = _planner.plan(self.position, target)
        self.special_case = _planner.is_special_case(self.position, target)

    def _start_next_order(self, tick: int) -> None:
        """Start picking up the first assigned order."""
        order = self.orders[0]
        previous = self.state
        self.state = PICKING_UP
        order.start_pickup()
        self._set_path_to(order.res_pos)
        self._record(EVENT_ACCEPTED, order.id, previous, PICKING_UP, tick)

    def _handle_arrival(self, tick: int) -> bool:
        """Process arrival at the end of the current leg.

        Returns:
            True if the rider has a new leg to travel in this tick, False if
            the rider should stop moving for the rest of the tick.
        """
        order = self.active_order
        if order is None:
            self.state = IDLE
            return False
        if self.state == PICKING_UP:
            previous = self.state
            self.state = DELIVERING
            order.start_delivery()
            self._set_path_to(order.cus_pos)
            self._record(EVENT_ARRIVED_MERCHANT, order.id, previous, DELIVERING, tick)
            return True
        if self.state == DELIVERING:
            order.complete(tick)
            self.orders.pop(0)
            self.completed_count += 1
            previous = self.state
            self.state = IDLE
            self.path = []
            self.special_case = False
            self._record(EVENT_DELIVERED, order.id, previous, IDLE, tick)
            if self.orders:
                self._start_next_order(tick)
                return True
            return False
        self.state = IDLE
        return False

    def _advance(self, remaining: int) -> int:
        """Move toward the next waypoint along one axis.

        Args:
            remaining: Units of movement still available this tick.

        Returns:
            Units of movement left after this step.
        """
        tx, ty = self.path[0]
        if self.x != tx:
            step = min(remaining, abs(tx - self.x))
            self.x += step if tx > self.x else -step
            remaining -= step
        elif self.y != ty:
            step = min(remaining, abs(ty - self.y))
            self.y += step if ty > self.y else -step
            remaining -= step
        if (self.x, self.y) == (tx, ty):
            self.path.pop(0)
        return remaining

    # ------------------------------------------------------------------ #
    # Logging
    # ------------------------------------------------------------------ #
    def _record(self, event: str, order_id: Optional[int], from_state: int,
                to_state: int, tick: Optional[int] = None) -> None:
        """Append a status-change entry to the rider log.

        Args:
            event: One of the EVENT_* names.
            order_id: Related order id, or None.
            from_state: State before the change.
            to_state: State after the change.
            tick: Simulated time; the current tick is used when omitted.
        """
        entry = {
            "tick": _current_tick() if tick is None else tick,
            "event": event,
            "rider_id": self.rider_id,
            "order_id": order_id,
            "from_state": from_state,
            "to_state": to_state,
            "x": self.x,
            "y": self.y,
        }
        self.log.append(entry)
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]
        logger.info("Rider %d: %s (order %s) at (%d,%d)",
                    self.rider_id, event, order_id, self.x, self.y)
