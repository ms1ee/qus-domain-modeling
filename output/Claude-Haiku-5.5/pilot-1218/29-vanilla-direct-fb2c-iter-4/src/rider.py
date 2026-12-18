"""Rider model: state machine, movement and event logging.

State transitions:
    Idle (0) -> Picking Up (1) when an order is accepted,
    Picking Up (1) -> Delivering (2) on arrival at the restaurant,
    Delivering (2) -> Idle (0) on delivery to the customer.

A rider continues along its continuous route within a tick: if it reaches
the restaurant with movement left in the tick, the rest is spent heading
to the customer. A delivery ends the rider's movement for that tick.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

from globalvar import get_value
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

INITIAL_X = 435
INITIAL_Y = 385
DEFAULT_SPEED = 10

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current horizontal coordinate.
        y: Current vertical coordinate.
        speed: Units travelled per tick.
        state: One of IDLE, PICKING_UP, DELIVERING.
        orders: Assigned orders; the first entry is the one being served.
        special_case: True while the rider is off the street grid.
        log: Chronological list of event dictionaries. Each entry has the
            keys ``event``, ``order_id``, ``tick`` (also exposed as
            ``time``), ``x``, ``y`` (also exposed as ``position``) and
            ``state``.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the default depot position.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = rider_id
        self.x = INITIAL_X
        self.y = INITIAL_Y
        self.speed = DEFAULT_SPEED
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = not PathPlanner.is_on_street(self.x, self.y)
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def is_idle(self) -> bool:
        """True when the rider is idle and has no assigned orders."""
        return self.state == IDLE and not self.orders

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider's log.

        Args:
            event: Event name such as ``"accepted_order"``.
            order_id: Related order number, or None.
        """
        tick = get_value("tick", 0)
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": tick,
            "time": tick,
            "x": self.x,
            "y": self.y,
            "position": (self.x, self.y),
            "state": self.state,
        })

    def _current_target(self) -> Tuple[int, int]:
        """Return the destination for the current state."""
        order = self.orders[0]
        return order.res_pos if self.state == PICKING_UP else order.cus_pos

    def move(self) -> None:
        """Advance the rider by one tick.

        Accepts a new order when idle, moves up to ``speed`` units along the
        grid, and processes arrival at the restaurant and at the customer.
        Leftover movement after reaching the restaurant continues toward
        the customer within the same tick.
        """
        if self.state != IDLE and not self.orders:
            # Consistency repair: a busy rider without orders becomes idle.
            self.state = IDLE
            self._record("reset_idle", None)
            return
        if self.state == IDLE:
            if not self.orders:
                return
            self.state = PICKING_UP
            self._record("accepted_order", self.orders[0].id)

        budget = self.speed
        while True:
            tx, ty = self._current_target()
            if self.position == (tx, ty):
                if self._on_arrival() != "pickup":
                    break
                continue
            if budget <= 0:
                break
            before = abs(tx - self.x) + abs(ty - self.y)
            self.x, self.y = _PLANNER.next_position(
                self.x, self.y, tx, ty, budget)
            after = abs(tx - self.x) + abs(ty - self.y)
            budget -= before - after
            self.special_case = not PathPlanner.is_on_street(self.x, self.y)

    def _on_arrival(self) -> Optional[str]:
        """Process arrival at the current destination and log the event.

        Returns:
            ``"pickup"`` after reaching the restaurant, ``"delivery"`` after
            reaching the customer, or None if nothing changed.
        """
        order = self.orders[0]
        if self.state == PICKING_UP:
            self.state = DELIVERING
            self._record("arrived_at_merchant", order.id)
            return "pickup"
        if self.state == DELIVERING:
            finished = self.orders.pop(0)
            finished.mark_completed(get_value("tick", 0))
            self.state = IDLE
            self._record("delivered_to_customer", finished.id)
            return "delivery"
        return None

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
        }
