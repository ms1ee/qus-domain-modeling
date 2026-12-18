"""Rider model: movement, state transitions and event logging.

State machine:
    0 idle       -> 1 picking up  when an order is present in ``orders``
    1 picking up -> 2 delivering  on arrival at the restaurant
    2 delivering -> 0 idle        on delivery (or 1 if more orders wait)

Each call to ``move()`` is one tick. A tick in which an idle rider accepts
an order only performs the state transition; movement starts on the next tick.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from config import DEFAULT_CONFIG
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

_STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position.
        speed: Movement budget in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True when directly above/below the current target.
        log: Event dictionaries with keys "event" and "order_id", plus
            "tick", "rider_id", "x", "y" and "state".
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the configured start position.

        Args:
            rider_id: Unique rider identifier.
        """
        cfg = globalvar.get_value("config") or DEFAULT_CONFIG
        self.rider_id: int = rider_id
        self.x: int = int(cfg["rider_start_x"])
        self.y: int = int(cfg["rider_start_y"])
        self.speed: int = int(cfg["rider_speed"])
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)
        logger.info("Rider %d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    @property
    def status_name(self) -> str:
        """Human readable state, including 'assigned' for queued riders."""
        if self.state == STATE_IDLE and self.orders:
            return "assigned"
        return _STATE_NAMES.get(self.state, "unknown")

    def _tick(self) -> int:
        """Return the current simulation tick from the global store."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": self._tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def current_target(self) -> Optional[Tuple[int, int]]:
        """Return the active destination, or None if no orders are held."""
        if not self.orders:
            return None
        order = self.orders[0]
        if self.state == STATE_DELIVERING:
            return order.customer_x, order.customer_y
        return order.restaurant_x, order.restaurant_y

    def _update_special_case(self, tx: int, ty: int) -> None:
        """Refresh the special-case flag for the given target."""
        self.special_case = _PLANNER.is_special_case(self.x, self.y, tx, ty)

    def _begin_pickup(self) -> None:
        """Transition from idle to picking up for the first queued order."""
        self.state = STATE_PICKING_UP
        order = self.orders[0]
        order.status = "picking_up"
        self._record("accepted_order", order.order_id)
        logger.info("Rider %d accepted order %d", self.rider_id, order.order_id)

    def _arrive(self) -> None:
        """Handle arrival at the current target (restaurant or customer)."""
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self._record("arrived_at_merchant", order.order_id)
            logger.info("Rider %d reached restaurant for order %d",
                        self.rider_id, order.order_id)
            return

        if self.state == STATE_DELIVERING:
            order.status = "completed"
            order.completion_time = self._tick()
            self.orders.pop(0)
            self._record("delivered_to_customer", order.order_id)
            logger.info("Order %d delivered by rider %d at tick %d",
                        order.order_id, self.rider_id, order.completion_time)
            if self.orders:
                self._begin_pickup()
            else:
                self.state = STATE_IDLE
                self.special_case = False

    def move(self) -> None:
        """Advance this rider by one tick.

        An idle rider that has been assigned an order performs only the
        transition to picking up on this tick. Otherwise the rider moves at
        most ``speed`` units toward the active target, and arrival transitions
        are handled and logged.
        """
        if self.state == STATE_IDLE:
            if not self.orders:
                self.special_case = False
                return
            self._begin_pickup()
            return

        if not self.orders:
            self.state = STATE_IDLE
            self.special_case = False
            return

        tx, ty = self.current_target()
        self._update_special_case(tx, ty)
        if (self.x, self.y) != (tx, ty):
            self.x, self.y = _PLANNER.next_position(
                self.x, self.y, tx, ty, self.speed)
            self._update_special_case(tx, ty)
        if (self.x, self.y) == (tx, ty):
            self._arrive()
