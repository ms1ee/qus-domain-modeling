"""Rider entity: state machine, movement and event log."""

import logging
from typing import Any, Dict, List, Optional

from config import param
from globalvar import get_value
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: All orders assigned to this rider, including completed ones.
        special_case: True when the rider shares a row or column with the
            current target (straight-line movement).
        log: Event entries with keys ``event``, ``order_id``, ``tick``,
            ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the configured start location.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self.x = int(param("rider_start_x"))
        self.y = int(param("rider_start_y"))
        self.speed = int(param("rider_initial_speed"))
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": int(get_value("tick", 0)),
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def active_orders(self) -> List[Any]:
        """Return assigned orders that have not been delivered."""
        return [o for o in self.orders if o.status != "completed"]

    def active_order_count(self) -> int:
        """Return the number of undelivered orders."""
        return len(self.active_orders())

    def current_order(self) -> Optional[Any]:
        """Return the undelivered order being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def move(self) -> None:
        """Advance the rider by one tick.

        Performs the state transitions:
        idle -> picking up when an order is assigned,
        picking up -> delivering on reaching the restaurant,
        delivering -> picking up (or idle) on completing delivery.
        """
        tick = int(get_value("tick", 0))
        if self.state == IDLE:
            nxt = self.current_order()
            if nxt is None:
                return
            self.state = PICKING_UP
            self._record("accepted_order", nxt.id)

        order = self.current_order()
        if order is None:
            self.state = IDLE
            return

        target = order.res_pos if self.state == PICKING_UP else order.cus_pos
        self.x, self.y = self._planner.step((self.x, self.y), target, self.speed)
        self.special_case = self.x == target[0] or self.y == target[1]
        if (self.x, self.y) != target:
            return

        if self.state == PICKING_UP:
            self.state = DELIVERING
            self._record("arrived_at_merchant", order.id)
        else:
            order.complete(tick)
            self._record("delivered_to_customer", order.id)
            nxt = self.current_order()
            if nxt is None:
                self.state = IDLE
            else:
                self.state = PICKING_UP
                self._record("accepted_order", nxt.id)
        logger.debug("Rider %d state now %d", self.rider_id, self.state)
