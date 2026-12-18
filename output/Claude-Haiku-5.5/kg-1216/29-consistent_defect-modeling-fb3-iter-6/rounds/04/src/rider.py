"""Rider model: state machine, movement and delivery history.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (en route to the restaurant)
    2 - delivering (en route to the customer)

Two histories are kept:
    log      - events only, each entry is {"event": str, "order_id": int|None}
    records  - detailed snapshots with time, position and state for display
"""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

# Initial rider attributes (PRD §2.1): speed 10 units/tick, spawn at (400, 400).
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

_planner = PathPlanner()


class Rider:
    """A delivery rider that moves on the street grid and serves orders."""

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the spawn point (400, 400) in idle state.

        Args:
            rider_id: Unique identifier of the rider.
        """
        self.rider_id: int = int(rider_id)
        self.x: int = SPAWN_X
        self.y: int = SPAWN_Y
        self.speed: int = RIDER_SPEED
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self.records: List[Dict[str, Any]] = []
        self._record("spawn", None)

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def position(self) -> tuple:
        """Current ``(x, y)`` position as a tuple."""
        return (self.x, self.y)

    def active_orders(self) -> List[Any]:
        """Return orders assigned to this rider that are not yet completed."""
        return [order for order in self.orders if order.status != "completed"]

    def _now(self) -> int:
        """Return the current simulated time."""
        return int(globalvar.get_value("current_time", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event to ``log`` and a detailed snapshot to ``records``."""
        self.log.append({"event": event, "order_id": order_id})
        self.records.append({
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _step_towards(self, tx: int, ty: int) -> bool:
        """Move one tick toward ``(tx, ty)``.

        Returns:
            True if the rider has arrived at the target after this move.
        """
        nx, ny, special = _planner.next_position(self.x, self.y, tx, ty, self.speed)
        self.x, self.y = nx, ny
        self.special_case = special
        return (nx, ny) == (tx, ty)

    def move(self) -> None:
        """Advance the rider by one tick, handling state transitions.

        Transitions:
            - Idle -> Picking up when an order is assigned (logs
              ``accepted_order``).
            - Picking up -> Delivering on reaching the restaurant (logs
              ``arrived_at_merchant``).
            - Delivering -> Picking up (next order) or Idle on delivery
              (logs ``delivered_to_customer``).
        """
        active = self.active_orders()

        if self.state == STATE_IDLE:
            if active:
                self.state = STATE_PICKING_UP
                self._record("accepted_order", active[0].id)
            return

        if not active:
            logger.warning("Rider %s in state %s without active orders; resetting to idle",
                           self.rider_id, self.state)
            self.state = STATE_IDLE
            self.special_case = False
            return

        order = active[0]
        if self.state == STATE_PICKING_UP:
            if self._step_towards(order.restaurant_x, order.restaurant_y):
                order.status = "picked_up"
                self.state = STATE_DELIVERING
                self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            if self._step_towards(order.customer_x, order.customer_y):
                order.complete(self._now())
                self._record("delivered_to_customer", order.id)
                self.state = STATE_PICKING_UP if self.active_orders() else STATE_IDLE
        else:
            logger.error("Rider %s has unknown state %s; resetting to idle",
                         self.rider_id, self.state)
            self.state = STATE_IDLE
