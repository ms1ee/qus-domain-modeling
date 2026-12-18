"""Rider model: state machine, movement and order execution."""

from __future__ import annotations

import logging
import math
from typing import Any, Dict, List, Optional

import globalvar
from config import DEFAULT_RIDER_SPEED, INITIAL_RIDER_X, INITIAL_RIDER_Y
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

# Rider states
IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Order status values used by riders
_ORDER_PICKING_UP = "picking_up"
_ORDER_DELIVERING = "delivering"

_planner = PathPlanner()


def _current_tick() -> int:
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("tick", 0) or 0)


class Rider:
    """A delivery rider that moves across the grid and executes orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position.
        speed: Units moved per tick.
        state: IDLE (0), PICKING_UP (1) or DELIVERING (2).
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while the rider is directly above or below its target.
        log: Status change records, each a dict with at least the keys
            "event" and "order_id".
        distance_travelled: Total Euclidean distance moved.
        completed_count: Number of orders delivered.
    """

    def __init__(self, rider_id: int, speed: int = DEFAULT_RIDER_SPEED) -> None:
        """Create a rider at the initial road location in idle state.

        Args:
            rider_id: Unique identifier.
            speed: Units moved per tick.
        """
        self.rider_id = rider_id
        self.x = INITIAL_RIDER_X
        self.y = INITIAL_RIDER_Y
        self.speed = speed
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.distance_travelled = 0.0
        self.completed_count = 0
        self._record("spawn", None)
        logger.info("Rider %d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    @property
    def position(self) -> tuple:
        """Return the current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def is_idle(self) -> bool:
        """Return True when the rider has no orders and is in idle state."""
        return self.state == IDLE and not self.orders

    @property
    def state_name(self) -> str:
        """Return a human readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status change entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order id, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d event=%s order=%s", self.rider_id, event, order_id)

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles state transitions:
            Idle -> Picking Up when an order is assigned (logs accepted_order).
            Picking Up -> Delivering on reaching the restaurant
                (logs arrived_at_merchant).
            Delivering -> Idle on reaching the customer
                (logs delivered_to_customer and removes the order).
        """
        if not self.orders:
            if self.state != IDLE:
                logger.warning(
                    "Rider %d had state %d without orders; resetting to idle",
                    self.rider_id,
                    self.state,
                )
                self.state = IDLE
            self.special_case = False
            return

        order = self.orders[0]
        if self.state == IDLE:
            self.state = PICKING_UP
            order.status = _ORDER_PICKING_UP
            self._record("accepted_order", order.id)

        target = order.restaurant_pos if self.state == PICKING_UP else order.customer_pos
        tx, ty = target
        nx, ny = _planner.next_step(self.x, self.y, tx, ty, self.speed)
        self.distance_travelled += math.hypot(nx - self.x, ny - self.y)
        self.x, self.y = nx, ny
        self.special_case = nx == tx and ny != ty

        if (nx, ny) != (tx, ty):
            return

        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.status = _ORDER_DELIVERING
            self._record("arrived_at_merchant", order.id)
            return

        self._record("delivered_to_customer", order.id)
        order.complete(_current_tick())
        self.orders.pop(0)
        self.completed_count += 1
        self.special_case = False
        if self.orders:
            self.state = PICKING_UP
            next_order = self.orders[0]
            next_order.status = _ORDER_PICKING_UP
            self._record("accepted_order", next_order.id)
        else:
            self.state = IDLE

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
            "completed_count": self.completed_count,
            "distance_travelled": round(self.distance_travelled, 2),
            "log": self.log,
        }
