"""Rider model: state machine, movement and event logging."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

START_X = 435
START_Y = 385
DEFAULT_SPEED = 10
MAX_TRANSITIONS_PER_TICK = 16


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Units moved per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True while the rider is directly above or below its
            current target and moving along a single axis.
        log: Chronological list of status-change entries (dicts with keys
            "event", "order_id", "time", "x", "y", "state").
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the default start position, idle.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id = rider_id
        self.x = START_X
        self.y = START_Y
        self.speed = int(globalvar.get_value("rider_speed", DEFAULT_SPEED))
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def is_idle(self) -> bool:
        """True when the rider is idle and has no assigned orders."""
        return self.state == STATE_IDLE and not self.orders

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _now(self) -> int:
        """Return the current simulation tick."""
        return globalvar.get_value("time", 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log.

        Args:
            event: Event name, e.g. "accepted_order".
            order_id: Related order id, or None.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _advance(self, target: Tuple[int, int], budget: int) -> int:
        """Move toward ``target`` along streets using at most ``budget``.

        Args:
            target: Grid point to approach.
            budget: Movement units available this tick.

        Returns:
            Movement units left over after this leg.
        """
        tx, ty = int(target[0]), int(target[1])
        new_x, new_y = self._planner.next_position(
            self.x, self.y, tx, ty, budget)
        # Movement is monotone toward the target on each axis, so the
        # distance travelled equals the Manhattan distance moved.
        used = abs(new_x - self.x) + abs(new_y - self.y)
        self.x, self.y = new_x, new_y
        self.special_case = (self.x == tx and self.y != ty) or (
            self.y == ty and self.x != tx)
        return budget - used

    def move(self) -> None:
        """Advance the rider by one tick, applying state transitions.

        Each tick the rider has ``speed`` units of movement. Transitions:
            Idle -> Picking up when an order is assigned.
            Picking up -> Delivering on reaching the restaurant.
            Delivering -> Idle on completing the delivery.
        Leftover movement after a transition is used for the next leg.
        """
        budget = self.speed
        for _ in range(MAX_TRANSITIONS_PER_TICK):
            if self.state == STATE_IDLE:
                if not self.orders:
                    break
                order = self.orders[0]
                self.state = STATE_PICKING_UP
                order.status = "picking_up"
                self._record("accepted_order", order.id)
                continue

            if budget <= 0:
                break

            if not self.orders:
                logger.warning("Rider %s was busy without orders; resetting",
                               self.rider_id)
                self.state = STATE_IDLE
                self.special_case = False
                break

            order = self.orders[0]
            if self.state == STATE_PICKING_UP:
                target = (int(order.res_pos[0]), int(order.res_pos[1]))
            elif self.state == STATE_DELIVERING:
                target = (int(order.cus_pos[0]), int(order.cus_pos[1]))
            else:
                logger.warning("Rider %s had invalid state %s; resetting",
                               self.rider_id, self.state)
                self.state = STATE_IDLE
                break

            budget = self._advance(target, budget)
            if self.position != target:
                break

            if self.state == STATE_PICKING_UP:
                self.state = STATE_DELIVERING
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id)
            else:
                self._complete_order()

    def _complete_order(self) -> None:
        """Finish the active order, release the rider and log the event."""
        order = self.orders.pop(0)
        order.mark_completed(self._now())
        self.state = STATE_IDLE
        self.special_case = False
        self._record("delivered_to_customer", order.id)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "order_ids": [order.id for order in self.orders],
            "special_case": self.special_case,
        }
