"""Rider model: state machine, movement along streets and status logging.

State machine:

* ``IDLE`` (0) -> ``PICKING_UP`` (1) once an order is assigned. The rider
  starts moving on the same tick the assignment is accepted.
* ``PICKING_UP`` (1) -> ``DELIVERING`` (2) on arrival at the restaurant.
* ``DELIVERING`` (2) -> ``IDLE`` (0) on delivery, or ``PICKING_UP`` (1) for
  the next queued order.

Every transition is appended to :attr:`Rider.log` as a dict with the keys
``event`` and ``order_id``, among others.
"""

from __future__ import annotations

import functools
import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import CELL_SIZE, Point, PathPlanner, road_points

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
MAX_WAIT_TICKS = 3
DEFAULT_DELIVERY_FEE = 30
DEFAULT_SPEED = 10
INTERIOR_MIN = 50
INTERIOR_MAX = 750


def _current_tick() -> int:
    """Return the current simulation tick from the global store."""
    return int(globalvar.get_value("current_tick", 0))


@functools.lru_cache(maxsize=None)
def spawn_points() -> Tuple[Point, ...]:
    """Return interior road points suitable for spawning riders.

    A spawn point lies on a street (exactly one coordinate is a multiple of
    the cell size), is not on the outer boundary of the map, and is not a
    grid intersection or cell-center location.

    Returns:
        Tuple of candidate spawn points.
    """
    return tuple(
        point
        for point in road_points()
        if (point[0] % CELL_SIZE == 0) != (point[1] % CELL_SIZE == 0)
        and INTERIOR_MIN <= point[0] <= INTERIOR_MAX
        and INTERIOR_MIN <= point[1] <= INTERIOR_MAX
    )


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: Assigned orders; the first element is the active order.
        special_case: True when the current leg is a straight, turn-free move.
        path: Remaining waypoints of the current leg.
        log: Chronological list of status-change entries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a street point with a reasonable speed.

        Args:
            rider_id: Unique identifier issued by the system.
        """
        self.rider_id: int = rider_id
        candidates = spawn_points()
        self.x, self.y = candidates[(rider_id * 37) % len(candidates)]
        self.speed: int = DEFAULT_SPEED
        self.state: int = IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.path: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self.wait_ticks: int = 0
        self.planner = PathPlanner()
        self._record("spawn", None)

    @property
    def status_text(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log.

        Args:
            event: Event name such as ``accepted_order``.
            order_id: Related order identifier, or None.
        """
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": _current_tick(),
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def _target(self) -> Optional[Point]:
        """Return the current destination based on the state, if any."""
        if not self.orders:
            return None
        order = self.orders[0]
        if self.state == PICKING_UP:
            return order.restaurant
        if self.state == DELIVERING:
            return order.customer
        return None

    def _plan_to_target(self) -> None:
        """Compute the route from the current position to the target."""
        target = self._target()
        here = (self.x, self.y)
        if target is None:
            self.path = []
            self.special_case = False
            return
        self.special_case = PathPlanner.is_direct(here, target)
        self.path = self.planner.plan(here, target)

    def _reset_to_idle(self) -> None:
        """Clear route information and return to the idle state."""
        self.state = IDLE
        self.path = []
        self.special_case = False
        self.wait_ticks = 0

    def _is_blocked(self) -> bool:
        """Return True if the next waypoint is occupied by another rider.

        The rider waits up to :data:`MAX_WAIT_TICKS` ticks before proceeding,
        which prevents deadlocks when two riders face each other.
        """
        if not self.path:
            return False
        next_point = self.path[0]
        if next_point == self._target():
            return False
        for other in globalvar.get_value("riders", []):
            if other is self:
                continue
            if (other.x, other.y) == next_point:
                return True
        return False

    def _advance(self, budget: int) -> int:
        """Move along the planned path using up to ``budget`` units.

        Args:
            budget: Distance the rider may travel this tick.

        Returns:
            Unused budget.
        """
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx == 0 and dy == 0:
                self.path.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            if (self.x, self.y) == (tx, ty):
                self.path.pop(0)
        return budget

    def _on_arrival(self) -> None:
        """Handle reaching the restaurant or the customer."""
        order = self.orders[0]
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.set_status("delivering")
            self._record("arrived_at_merchant", order.id)
            self._plan_to_target()
        elif self.state == DELIVERING:
            self.orders.pop(0)
            order.complete(_current_tick())
            fee = int(globalvar.get_value("delivery_fee", DEFAULT_DELIVERY_FEE))
            globalvar.set_value("funds", int(globalvar.get_value("funds", 0)) + fee)
            self._record("delivered_to_customer", order.id)
            if self.orders:
                self.state = PICKING_UP
                self.orders[0].set_status("picking_up")
                self._plan_to_target()
            else:
                self._reset_to_idle()

    def move(self) -> None:
        """Advance this rider by one tick.

        Handles the idle -> picking up transition on assignment (movement
        starts on the same tick), route planning when no route is set,
        movement along the route, arrival at merchant/customer and delivery
        completion.
        """
        if self.state == IDLE:
            if not self.orders:
                return
            self.state = PICKING_UP
            self.orders[0].set_status("picking_up")
            self._record("accepted_order", self.orders[0].id)
            self._plan_to_target()

        if not self.orders:
            logger.warning("Rider %s was busy without orders; resetting", self.rider_id)
            self._reset_to_idle()
            return

        if not self.path and (self.x, self.y) != self._target():
            self._plan_to_target()

        if self._is_blocked():
            self.wait_ticks += 1
            if self.wait_ticks <= MAX_WAIT_TICKS:
                return
            logger.debug("Rider %s proceeding after waiting", self.rider_id)
        self.wait_ticks = 0

        self._advance(self.speed)
        if not self.path:
            if (self.x, self.y) == self._target():
                self._on_arrival()
            else:
                self._plan_to_target()

    def recover(self) -> None:
        """Restore a consistent state after an unexpected error."""
        if not self.orders:
            self._reset_to_idle()
            return
        if self.state == IDLE:
            self.state = PICKING_UP
        self._plan_to_target()

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable representation of the rider.

        Returns:
            Dictionary with the rider's attributes and log.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "log": self.log,
        }
