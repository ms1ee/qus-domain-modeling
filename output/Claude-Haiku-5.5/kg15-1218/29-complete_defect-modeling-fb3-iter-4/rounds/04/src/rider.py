"""Rider model: state machine, movement along streets and event logging.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (en route to the restaurant)
    2 - delivering (en route to the customer)
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
VALID_STATES = (STATE_IDLE, STATE_PICKING_UP, STATE_DELIVERING)

# Riders start at the center point of the grid cell that contains the map
# center: (400 // 100) * 100 + 50 = 450 on both axes.
START_POSITION: Tuple[int, int] = (450, 450)
# Movement speed in units per tick.
DEFAULT_SPEED = 10


class Position(tuple):
    """An ``(x, y)`` tuple that can also be called to return a plain tuple.

    Using a tuple subclass lets ``rider.position`` behave as a coordinate
    attribute (``rider.position == (x, y)``) while ``rider.position()``
    continues to work for existing callers.
    """

    def __new__(cls, x: int, y: int) -> "Position":
        return super().__new__(cls, (x, y))

    def __call__(self) -> Tuple[int, int]:
        """Return the coordinates as a plain tuple."""
        return (self[0], self[1])


class Rider:
    """A delivery rider that moves on the street grid and serves orders."""

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the default starting position.

        The creation is logged with the ``"spawn"`` event.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        config = globalvar.get_value("config") or {}
        self.rider_id: int = rider_id
        self.x: int = START_POSITION[0]
        self.y: int = START_POSITION[1]
        self.speed: int = int(config.get("rider_speed", DEFAULT_SPEED))
        self.state: int = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self.planner = PathPlanner()
        self._record("spawn", None)

    @property
    def position(self) -> Position:
        """Current ``(x, y)`` position as a tuple-like attribute."""
        return Position(self.x, self.y)

    def current_order(self) -> Optional[Any]:
        """Return the order being served now, or ``None`` when no orders exist."""
        return self.orders[0] if self.orders else None

    @staticmethod
    def _now() -> int:
        """Return the current simulated tick from the global store."""
        return int(globalvar.get_value("simulated_time") or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status record to the rider log.

        Args:
            event: One of ``spawn``, ``accepted_order``, ``arrived_at_merchant``,
                ``delivered_to_customer``.
            order_id: Related order identifier, or ``None``.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %s event=%s order=%s", self.rider_id, event, order_id)

    def move(self) -> Optional[Any]:
        """Advance this rider by one tick.

        Handles the state transitions:
            idle -> picking up when an order is present (logs ``accepted_order``),
            picking up -> delivering on reaching the restaurant
                (logs ``arrived_at_merchant``),
            delivering -> idle on reaching the customer
                (logs ``delivered_to_customer``).

        Returns:
            The completed ``Order`` if a delivery finished this tick,
            otherwise ``None``.
        """
        order = self.current_order()
        if order is None:
            self.state = STATE_IDLE
            return None

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            self._record("accepted_order", order.id)

        target = order.res_pos if self.state == STATE_PICKING_UP else order.cus_pos
        if (self.x, self.y) != tuple(target):
            self.x, self.y, self.special_case = self.planner.next_step(
                self.x, self.y, target[0], target[1], self.speed
            )

        if (self.x, self.y) != tuple(target):
            return None

        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            self._record("arrived_at_merchant", order.id)
            return None

        return self._complete_current_order()

    def _complete_current_order(self) -> Any:
        """Finish the current delivery and release the order from the rider.

        Returns:
            The completed order.
        """
        order = self.orders.pop(0)
        order.mark_completed(self._now())
        self.state = STATE_IDLE
        self.special_case = False
        self._record("delivered_to_customer", order.id)
        return order

    def reset_if_inconsistent(self) -> bool:
        """Repair an inconsistent rider state after an unexpected error.

        Returns:
            ``True`` when a repair was performed.
        """
        repaired = False
        if self.state not in VALID_STATES:
            self.state = STATE_IDLE
            repaired = True
        if not self.orders and self.state != STATE_IDLE:
            self.state = STATE_IDLE
            repaired = True
        return repaired

    def __repr__(self) -> str:
        return f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), state={self.state})"
