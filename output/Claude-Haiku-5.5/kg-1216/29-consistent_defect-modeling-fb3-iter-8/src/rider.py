"""Rider entity: movement, state machine and delivery bookkeeping.

State machine:
    0 (idle)        -> 1 (picking up)   when an order is assigned
    1 (picking up)  -> 2 (delivering)   on arrival at the restaurant
    2 (delivering)  -> 1 or 0           on delivery (1 if more orders remain)
"""

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

import globalvar
from config import RIDER_SPAWN_X, RIDER_SPAWN_Y
from order_model import (STATUS_COMPLETED, STATUS_DELIVERING,
                         STATUS_PICKING_UP, Order)
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

# Initial rider speed in units per tick (PRD section 2.1).
RIDER_INITIAL_SPEED = 10

RIDER_IDLE = 0
RIDER_PICKING_UP = 1
RIDER_DELIVERING = 2

STATE_NAMES: Dict[int, str] = {
    RIDER_IDLE: "idle",
    RIDER_PICKING_UP: "picking up",
    RIDER_DELIVERING: "delivering",
}

OCCUPIED_KEY = "occupied_positions"
TICK_ACTIVE_KEY = "tick_active"


def _tick_claims() -> Optional[Set[Tuple[int, int]]]:
    """Return the per-tick position claims, or None outside a system tick.

    Collision avoidance only applies while :class:`SystemManager` is running a
    tick, so direct calls to :meth:`Rider.move` are not affected by state left
    over from earlier simulation runs.
    """
    if not globalvar.get_value(TICK_ACTIVE_KEY, False):
        return None
    claims = globalvar.get_value(OCCUPIED_KEY)
    if claims is None:
        claims = set()
        globalvar.set_value(OCCUPIED_KEY, claims)
    return claims


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates in map units.
        speed: Movement speed in units per tick.
        state: Current status (0 idle, 1 picking up, 2 delivering).
        orders: All orders ever assigned to the rider (delivery history
            included; completed orders stay in the list).
        special_case: True while a special movement rule (straight run or
            yielding to another rider) is in effect.
        log: Chronological list of status-change entries. Each entry is a
            dict with at least the keys ``"event"`` and ``"order_id"``.
    """

    def __init__(self, rider_id: int, x: int = RIDER_SPAWN_X,
                 y: int = RIDER_SPAWN_Y) -> None:
        """Create a rider idle at ``(x, y)`` (default: 400, 400).

        Args:
            rider_id: Unique identifier assigned by the system manager.
            x: Initial x coordinate (must lie on a street).
            y: Initial y coordinate (must lie on a street).
        """
        self.rider_id: int = rider_id
        self.x: int = x
        self.y: int = y
        self.speed: int = RIDER_INITIAL_SPEED
        self.state: int = RIDER_IDLE
        self.orders: List[Order] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self.planner = PathPlanner()
        self._record("spawn", None)

    @property
    def position(self) -> Tuple[int, int]:
        """Current position as ``(x, y)``."""
        return self.x, self.y

    @property
    def location(self) -> Tuple[int, int]:
        """Alias of :attr:`position`."""
        return self.x, self.y

    @property
    def pos(self) -> Tuple[int, int]:
        """Alias of :attr:`position`."""
        return self.x, self.y

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self) -> List[Order]:
        """Return the orders that are not yet delivered, in assignment order."""
        return [order for order in self.orders if order.status != STATUS_COMPLETED]

    def completed_orders(self) -> List[Order]:
        """Return the delivered orders (delivery history)."""
        return [order for order in self.orders if order.status == STATUS_COMPLETED]

    def _now(self) -> int:
        """Return the current simulated time."""
        return int(globalvar.get_value("simulated_time", 0))

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "state": self.state,
            "x": self.x,
            "y": self.y,
        }
        self.log.append(entry)
        logger.debug("Rider #%d %s (order %s) at tick %d",
                     self.rider_id, event, order_id, entry["time"])

    def move(self) -> None:
        """Advance the rider by one tick.

        Performs state transitions, pathfinding movement, arrival handling and
        order completion. During a system tick the rider's final position is
        claimed so that other riders avoid path conflicts.
        """
        try:
            self._advance()
        finally:
            claims = _tick_claims()
            if claims is not None:
                claims.add((self.x, self.y))

    def _advance(self) -> None:
        """Internal single-tick logic used by :meth:`move`."""
        active = self.active_orders()
        if not active:
            if self.state != RIDER_IDLE:
                self.state = RIDER_IDLE
            self.special_case = False
            return

        if self.state == RIDER_IDLE:
            self.state = RIDER_PICKING_UP
            active[0].status = STATUS_PICKING_UP
            self._record("accepted_order", active[0].id)

        order = active[0]
        target = order.restaurant if self.state == RIDER_PICKING_UP else order.customer
        self._step_towards(target)
        if self.position == target:
            self._handle_arrival(order)

    def _step_towards(self, target: Tuple[int, int]) -> None:
        """Move one tick toward ``target`` unless the next cell is claimed."""
        tx, ty = target
        self.special_case = self.planner.is_special_move(self.x, self.y, tx, ty)
        nx, ny = self.planner.next_position(self.x, self.y, tx, ty, self.speed)
        if (nx, ny) == self.position:
            return
        claims = _tick_claims()
        if claims is not None and (nx, ny) in claims:
            # Yield to a rider that already claimed the next position this tick.
            self.special_case = True
            logger.debug("Rider #%d yields at (%d, %d)", self.rider_id, self.x, self.y)
            return
        self.x, self.y = nx, ny

    def _handle_arrival(self, order: Order) -> None:
        """Apply state transitions when the rider reaches its target."""
        if self.state == RIDER_PICKING_UP:
            self.state = RIDER_DELIVERING
            order.status = STATUS_DELIVERING
            self._record("arrived_at_merchant", order.id)
            return

        order.complete(self._now())
        self._record("delivered_to_customer", order.id)
        remaining = self.active_orders()
        if remaining:
            self.state = RIDER_PICKING_UP
            remaining[0].status = STATUS_PICKING_UP
            self._record("accepted_order", remaining[0].id)
        else:
            self.state = RIDER_IDLE
            self.special_case = False
