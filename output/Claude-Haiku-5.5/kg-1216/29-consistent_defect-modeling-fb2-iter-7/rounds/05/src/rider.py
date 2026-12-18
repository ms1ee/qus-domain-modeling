"""Rider model: state machine, street movement and event logging.

Rider states:
    0 (IDLE): no active order.
    1 (PICKING_UP): travelling to the restaurant.
    2 (DELIVERING): travelling to the customer.

Each rider keeps a ``log`` of dictionaries with the keys ``event``,
``order_id``, ``tick``, ``x``, ``y`` and ``state``. Events are
``spawn``, ``accepted_order``, ``arrived_at_merchant`` and
``delivered_to_customer``.
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, NamedTuple, Optional, Tuple

import globalvar
from order_model import (
    STATUS_COMPLETED,
    STATUS_DELIVERING,
    STATUS_PICKING_UP,
)
from path_planner import PathPlanner, Point

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Spawn point as specified in the PRD (Section 2.1): location (400, 400).
SPAWN_X = 400
SPAWN_Y = 400
DEFAULT_SPEED = 10


class Location(NamedTuple):
    """An (x, y) map location. Compares equal to a plain (x, y) tuple."""

    x: int
    y: int


class Rider:
    """A delivery rider that moves along streets and serves orders in turn."""

    def __init__(
        self,
        rider_id: int,
        x: int = SPAWN_X,
        y: int = SPAWN_Y,
        speed: int = DEFAULT_SPEED,
    ) -> None:
        """Create a rider in the idle state.

        Args:
            rider_id: Unique identifier of the rider.
            x: Initial x coordinate (default 400).
            y: Initial y coordinate (default 400).
            speed: Movement speed in units per tick (default 10).
        """
        self.rider_id = rider_id
        self.x = x
        self.y = y
        self.speed = speed
        self.state = IDLE
        self.special_case = False
        self.orders: List[Any] = []
        self.route: List[Point] = []
        self.planner = PathPlanner()
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def location(self) -> Location:
        """Current location as a Location (x, y) object."""
        return Location(self.x, self.y)

    @property
    def position(self) -> Location:
        """Current position; alias of ``location``."""
        return self.location

    @property
    def pos(self) -> Location:
        """Current position; alias of ``location``."""
        return self.location

    def state_name(self) -> str:
        """Return a human readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _tick(self) -> int:
        """Return the current simulation tick."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an entry to the rider's event log."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": self._tick(),
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def active_order(self) -> Optional[Any]:
        """Return the first order that is not completed, or None."""
        for order in self.orders:
            if order.status != STATUS_COMPLETED:
                return order
        return None

    def active_order_count(self) -> int:
        """Return the number of orders that are not yet completed."""
        return sum(1 for order in self.orders if order.status != STATUS_COMPLETED)

    def is_idle(self) -> bool:
        """Return True if the rider has no active order."""
        return self.active_order() is None

    def _plan_to(self, target: Tuple[int, int]) -> None:
        """Plan the route from the current position to ``target``."""
        self.route = self.planner.plan((self.x, self.y), target)
        self.special_case = self.planner.special_case

    def _advance(self, budget: int) -> int:
        """Move along the next waypoint using up to ``budget`` units.

        Returns:
            The remaining movement budget for this tick.
        """
        tx, ty = self.route[0]
        dx = tx - self.x
        dy = ty - self.y
        distance = abs(dx) + abs(dy)
        if distance <= budget:
            self.x, self.y = tx, ty
            self.route.pop(0)
            return budget - distance
        if dx != 0:
            self.x += budget if dx > 0 else -budget
        else:
            self.y += budget if dy > 0 else -budget
        return 0

    def _handle_arrival(self) -> bool:
        """Apply state transitions when the current route is finished.

        Returns:
            True if a transition happened and movement may continue,
            False if the rider has nothing further to do.
        """
        order = self.active_order()

        if self.state == IDLE:
            if order is None:
                return False
            self.state = PICKING_UP
            order.status = STATUS_PICKING_UP
            self._record("accepted_order", order.id)
            self._plan_to(order.res_pos)
            return True

        if order is None:
            # Inconsistent state: no active order while on duty.
            self.state = IDLE
            self.special_case = False
            return False

        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.status = STATUS_DELIVERING
            self._record("arrived_at_merchant", order.id)
            self._plan_to(order.cus_pos)
            return True

        # DELIVERING: the order has reached the customer.
        order.complete(self._tick())
        self._record("delivered_to_customer", order.id)
        next_order = self.active_order()
        if next_order is None:
            self.state = IDLE
            self.special_case = False
            self.route = []
            return True
        self.state = PICKING_UP
        next_order.status = STATUS_PICKING_UP
        self._record("accepted_order", next_order.id)
        self._plan_to(next_order.res_pos)
        return True

    def _move_once(self) -> None:
        """Advance the rider by one tick worth of movement."""
        budget = self.speed
        while budget > 0:
            if self.route:
                budget = self._advance(budget)
            elif not self._handle_arrival():
                break

    def _recover_state(self) -> None:
        """Restore a consistent route after an unexpected error."""
        order = self.active_order()
        if order is None:
            self.state = IDLE
            self.special_case = False
            self.route = []
            return
        if self.state == IDLE:
            self.state = PICKING_UP
            order.status = STATUS_PICKING_UP
        target = order.cus_pos if self.state == DELIVERING else order.res_pos
        self._plan_to(target)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Moves up to ``speed`` units along the planned street route and
        performs any state transitions that occur on arrival. Errors are
        logged and the rider's state is recovered.
        """
        try:
            self._move_once()
        except Exception:  # noqa: BLE001 - error recovery requirement
            logger.exception("Rider %s failed to move; recovering", self.rider_id)
            self._recover_state()

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.to_dict() for order in self.orders],
        }
