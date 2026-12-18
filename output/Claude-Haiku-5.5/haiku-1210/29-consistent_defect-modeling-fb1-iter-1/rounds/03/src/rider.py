"""Rider model: state machine, movement and per-rider event log.

Rider states:
    0 (IDLE): no active order.
    1 (PICKING_UP): en route to the restaurant.
    2 (DELIVERING): en route to the customer.

Event log entries (``Rider.log``) are dictionaries with at least the keys
``"event"`` and ``"order_id"``. Events: ``spawn``, ``accepted_order``,
``arrived_at_merchant``, ``delivered_to_customer``.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

from globalvar import get_value
from order_model import STATUS_COMPLETED
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

START_X = 400
START_Y = 400
RIDER_SPEED = 20

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique integer identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick (fixed at 20).
        state: Current state (IDLE, PICKING_UP or DELIVERING).
        orders: Assigned orders, including completed ones as history.
        special_case: True while the rider is directly above or below its
            current target and moving vertically only.
        log: Chronological list of status-change records.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the starting position (400, 400), idle.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id: int = int(rider_id)
        self.x: int = START_X
        self.y: int = START_Y
        self.speed: int = RIDER_SPEED
        self.state: int = IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    # ----------------------------------------------------------- queries
    def current_order(self) -> Optional[Any]:
        """Return the first order that is not yet completed, or None."""
        for order in self.orders:
            if order.status != STATUS_COMPLETED:
                return order
        return None

    def active_order_count(self) -> int:
        """Return the number of orders not yet completed."""
        return sum(1 for o in self.orders if o.status != STATUS_COMPLETED)

    def is_idle(self) -> bool:
        """Return True if the rider has no active order."""
        return self.active_order_count() == 0

    def at(self, point: Tuple[int, int]) -> bool:
        """Return True if the rider is exactly at ``point``."""
        return self.x == point[0] and self.y == point[1]

    def status_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    # ---------------------------------------------------------- behaviour
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles all state transitions:
            * IDLE -> PICKING_UP when an order is present.
            * PICKING_UP -> DELIVERING on arrival at the restaurant.
            * DELIVERING -> PICKING_UP (next order) or IDLE on delivery.
        """
        order = self.current_order()
        if order is None:
            self.state = IDLE
            self.special_case = False
            return

        if self.state == IDLE:
            self._accept(order)

        if self.state == PICKING_UP:
            self._move_towards(order.res_pos)
            if self.at(order.res_pos):
                self.state = DELIVERING
                order.mark_delivering()
                self._record("arrived_at_merchant", order.id)
        elif self.state == DELIVERING:
            self._move_towards(order.cus_pos)
            if self.at(order.cus_pos):
                order.complete()
                self._record("delivered_to_customer", order.id)
                next_order = self.current_order()
                if next_order is None:
                    self.state = IDLE
                    self.special_case = False
                else:
                    self._accept(next_order)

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
            "log": list(self.log),
        }

    # ------------------------------------------------------------ helpers
    def _accept(self, order: Any) -> None:
        """Transition to PICKING_UP for ``order`` and log the acceptance."""
        self.state = PICKING_UP
        order.start_pickup()
        self._record("accepted_order", order.id)

    def _move_towards(self, target: Tuple[int, int]) -> None:
        """Move one tick toward ``target`` along the street grid."""
        tx, ty = target
        self.x, self.y = _PLANNER.next_position(self.x, self.y, tx, ty, self.speed)
        self.special_case = self.x == tx and self.y != ty

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change record to the rider log.

        Args:
            event: Event name.
            order_id: Related order ID, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": get_value("tick", 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %s: %s", self.rider_id, entry)
