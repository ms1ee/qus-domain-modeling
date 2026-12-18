"""Rider model: state machine, street-based movement and event log.

State transitions:
    Idle (0) -> Picking up (1) when an assigned order is accepted.
    Picking up (1) -> Delivering (2) on arrival at the restaurant.
    Delivering (2) -> Idle (0) on delivery, or -> Picking up (1) if more
    orders are queued.
"""

import logging
from typing import Any, Dict, List, Optional

from globalvar import get_value
from grid import coerce_coordinate
from order_model import (
    STATUS_DELIVERING,
    STATUS_PICKING_UP,
    Order,
)
from path_planner import PathPlanner
from settings import get_param

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Default spawn point: centre of the middle grid cell (cell 4, 4) of the 8x8 map.
SPAWN_X = 450
SPAWN_Y = 450


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (always within 0-800).
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True while moving straight toward a target directly
            above or below the rider.
        log: Chronological list of event dictionaries with keys ``event``,
            ``order_id``, ``tick``, ``x``, ``y`` and ``state``.
        distance_travelled: Total distance moved by the rider.
    """

    def __init__(self, rider_id: int, x: int = SPAWN_X, y: int = SPAWN_Y,
                 speed: Optional[int] = None) -> None:
        """Create a rider and log its spawn event.

        Args:
            rider_id: Unique identifier (integer).
            x: Initial x coordinate (default: centre of cell (4, 4), 450).
                Values outside 0-800 are clamped to the map.
            y: Initial y coordinate (default: centre of cell (4, 4), 450).
                Values outside 0-800 are clamped to the map.
            speed: Units per tick; defaults to the configured rider speed.

        Raises:
            TypeError: If rider_id is not an integer or a coordinate is not numeric.
            ValueError: If the speed is not positive.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise TypeError("rider_id must be an integer")
        self.rider_id: int = rider_id
        self.x: int = coerce_coordinate(x, "rider x")
        self.y: int = coerce_coordinate(y, "rider y")
        self.speed: int = int(speed if speed is not None else get_param("rider_speed"))
        if self.speed <= 0:
            raise ValueError("rider speed must be positive")
        self.state: int = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self.distance_travelled: int = 0
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------ helpers
    @staticmethod
    def _now() -> int:
        """Return the current simulated tick."""
        return int(get_value("current_tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an entry to the rider's event log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order identifier, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d event %s order=%s", self.rider_id, event, order_id)

    def _target_for(self, order: Order) -> tuple:
        """Return the current destination for ``order`` based on state."""
        if self.state == STATE_PICKING_UP:
            return order.restaurant
        return order.customer

    def _begin_pickup(self) -> None:
        """Start serving the first queued order (Idle/Delivering -> Picking up)."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.status = STATUS_PICKING_UP
        self._record("accepted_order", order.id)

    def _handle_arrival(self, order: Order, now: int) -> Optional[Order]:
        """Process arrival at the current destination.

        Args:
            order: The active order.
            now: Current tick.

        Returns:
            The completed order if a delivery finished, otherwise None.
        """
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.mark_picked_up(now)
            self._record("arrived_at_merchant", order.id)
            return None

        if self.state == STATE_DELIVERING:
            order.complete(now)
            self.orders.pop(0)
            self._record("delivered_to_customer", order.id)
            if self.orders:
                self._begin_pickup()
            else:
                self.state = STATE_IDLE
            return order
        return None

    # --------------------------------------------------------------- public API
    def is_idle(self) -> bool:
        """Return True if the rider is idle and has no orders."""
        return self.state == STATE_IDLE and not self.orders

    def move(self) -> Optional[Order]:
        """Advance the rider by one tick.

        Handles order acceptance, movement along streets up to ``speed``
        units, and state transitions on arrival.

        Returns:
            The order completed during this tick, or None.
        """
        if not self.orders:
            self.state = STATE_IDLE
            self.special_case = False
            return None

        if self.state == STATE_IDLE:
            self._begin_pickup()

        order = self.orders[0]
        tx, ty = self._target_for(order)
        budget = self.speed
        while budget > 0 and (self.x, self.y) != (tx, ty):
            nx, ny, used = PathPlanner.step_toward(self.x, self.y, tx, ty, budget)
            if used == 0:
                break
            self.x, self.y = nx, ny
            budget -= used
            self.distance_travelled += used
            order.distance += used

        self.special_case = PathPlanner.is_directly_aligned(self.x, self.y, tx, ty)

        if (self.x, self.y) == (tx, ty):
            return self._handle_arrival(order, self._now())
        return None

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
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }
