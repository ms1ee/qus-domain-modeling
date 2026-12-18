"""Rider model: state machine, movement along streets and event logging."""

from typing import Any, Dict, List, Optional

import globalvar
from path_planner import PathPlanner

RIDER_SPEED = 20
START_X = 400
START_Y = 400

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}
ACTIVE_STATUSES = ("assigned", "picking_up", "delivering")


class Rider:
    """A delivery rider that moves on the grid and fulfils assigned orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Units moved per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: All orders ever assigned (completed ones stay as history).
        special_case: True while moving straight towards an aligned target.
        log: Status-change records; each entry has keys "event" and "order_id".
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the start position (400, 400) in idle state.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id = rider_id
        self.x = START_X
        self.y = START_Y
        self.speed = RIDER_SPEED
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.planner = PathPlanner()
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        self.log.append(
            {
                "tick": int(globalvar.get_value("tick", 0)),
                "event": event,
                "order_id": order_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def active_orders(self) -> List[Any]:
        """Return orders that are assigned but not yet completed, in order."""
        return [o for o in self.orders if o.status in ACTIVE_STATUSES]

    def current_order(self) -> Optional[Any]:
        """Return the order the rider is currently working on, if any."""
        active = self.active_orders()
        return active[0] if active else None

    def is_idle(self) -> bool:
        """Return True if the rider has no active orders."""
        return not self.active_orders()

    def _step_towards(self, target: tuple) -> bool:
        """Move one tick towards ``target``.

        Returns:
            True if the rider is located exactly at the target afterwards.
        """
        tx, ty = target
        self.special_case = self.x == tx or self.y == ty
        self.x, self.y = self.planner.next_step((self.x, self.y), (tx, ty), self.speed)
        return (self.x, self.y) == (tx, ty)

    def move(self) -> None:
        """Advance the rider by one tick and apply state transitions.

        Transitions:
            idle -> picking up when an assigned order is accepted (logged as
            "accepted_order").
            picking up -> delivering on arrival at the restaurant (logged as
            "arrived_at_merchant").
            delivering -> picking up (or idle) on delivery (logged as
            "delivered_to_customer").
        """
        order = self.current_order()
        if order is None:
            self.state = STATE_IDLE
            self.special_case = False
            return

        if order.status == "assigned":
            order.status = "picking_up"
            self.state = STATE_PICKING_UP
            self._record("accepted_order", order.id)
            return

        if order.status == "picking_up":
            if self._step_towards(order.restaurant_pos):
                order.status = "delivering"
                self.state = STATE_DELIVERING
                self._record("arrived_at_merchant", order.id)
            return

        if order.status == "delivering":
            if self._step_towards(order.customer_pos):
                order.complete(int(globalvar.get_value("tick", 0)))
                self._record("delivered_to_customer", order.id)
                nxt = self.current_order()
                self.state = STATE_PICKING_UP if nxt is not None else STATE_IDLE
                self.special_case = False
