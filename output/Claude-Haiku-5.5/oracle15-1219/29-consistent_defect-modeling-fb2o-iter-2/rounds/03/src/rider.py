"""Rider model: state machine, movement along streets, and status logging.

Rider states:
    0 -- idle (available for new orders)
    1 -- picking up (en route to the restaurant)
    2 -- delivering (en route to the customer)
"""

import collections
import logging
from typing import Any, Dict, List, Optional, Tuple

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique identifier of the rider.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: Orders currently assigned and not yet delivered. A delivered
            order is removed from this list; the full history is kept by the
            OrderManager and in ``log``.
        special_case: Flag set while moving straight toward a target that is
            directly above or below the rider.
        log: Status change records, each a dict with keys ``time``, ``event``,
            ``order_id``, ``x``, ``y`` and ``state``.
        trail: Recent positions visited (used for route visualisation).
        trail_total: Total number of trail points ever recorded.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the default start position.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = rider_id
        self.x = config.RIDER_START_X
        self.y = config.RIDER_START_Y
        self.speed = config.RIDER_SPEED
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.trail: collections.deque = collections.deque(
            maxlen=config.TRAIL_LIMIT
        )
        self.trail_total = 0
        self._planner = PathPlanner()
        self._append_trail((self.x, self.y))
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _now() -> int:
        """Return the current simulated tick."""
        value = globalvar.get_value("tick")
        return value if isinstance(value, int) else 0

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status record to the rider log (bounded by LOG_LIMIT)."""
        self.log.append(
            {
                "time": self._now(),
                "event": event,
                "order_id": order_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )
        if len(self.log) > config.LOG_LIMIT:
            del self.log[: len(self.log) - config.LOG_LIMIT]

    def _append_trail(self, point: Tuple[int, int]) -> None:
        """Record a visited point for route visualisation."""
        self.trail.append(point)
        self.trail_total += 1

    def position(self) -> Tuple[int, int]:
        """Return the current position as ``(x, y)``."""
        return (self.x, self.y)

    def active_order(self) -> Optional[Any]:
        """Return the first assigned order that is not yet completed, or None."""
        for order in self.orders:
            if order.status != "completed":
                return order
        return None

    def active_order_count(self) -> int:
        """Return the number of orders that are not yet completed."""
        return sum(1 for order in self.orders if order.status != "completed")

    def is_idle(self) -> bool:
        """Return True if the rider is idle and has no active orders."""
        return self.state == STATE_IDLE and self.active_order() is None

    def trail_since(self, mark: int) -> List[Tuple[int, int]]:
        """Return the points recorded after a trail mark.

        Args:
            mark: Value of ``trail_total`` taken at the start of the interval.

        Returns:
            The position at the mark (if available) followed by all new points.
        """
        new_points = self.trail_total - mark
        if new_points <= 0:
            return [self.position()]
        items = list(self.trail)
        count = min(new_points + 1, len(items))
        return items[-count:]

    # ------------------------------------------------------------------
    # Movement and state transitions
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        State transitions performed here:
        * Idle -> Picking Up when an order is assigned ("accepted_order").
        * Picking Up -> Delivering on reaching the restaurant
          ("arrived_at_merchant").
        * Delivering -> Idle on completing the delivery
          ("delivered_to_customer"). A queued order is accepted on the
          following tick through the Idle -> Picking Up transition.
        """
        order = self.active_order()
        if order is None:
            if self.state != STATE_IDLE:
                self.state = STATE_IDLE
                self.special_case = False
            return

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            self._record("accepted_order", order.id)

        budget = self.speed
        if self.state == STATE_PICKING_UP:
            budget = self._travel_towards(order.restaurant, budget)
            if self.position() == tuple(order.restaurant):
                self.state = STATE_DELIVERING
                self.special_case = False
                self._record("arrived_at_merchant", order.id)

        if self.state == STATE_DELIVERING:
            self._travel_towards(order.customer, budget)
            if self.position() == tuple(order.customer):
                self._complete(order)

    def _travel_towards(self, target: Tuple[int, int], budget: int) -> int:
        """Move along streets toward ``target`` using up to ``budget`` units.

        Args:
            target: Destination ``(x, y)``.
            budget: Distance available in this tick.

        Returns:
            The remaining, unused budget.
        """
        tx, ty = target
        while budget > 0 and (self.x, self.y) != (tx, ty):
            nx, ny, used = self._planner.next_segment(
                self.x, self.y, tx, ty, budget
            )
            if used <= 0:
                break
            self.x, self.y = nx, ny
            budget -= used
            self._append_trail((nx, ny))
        self.special_case = PathPlanner.is_directly_above_or_below(
            self.x, self.y, tx, ty
        )
        return budget

    def _complete(self, order: Any) -> None:
        """Mark an order as delivered, release the rider, and log the event.

        The delivered order is removed from the rider's active list. Its full
        record remains available through the order manager history.
        """
        order.complete(self._now())
        self._record("delivered_to_customer", order.id)
        self.orders = [assigned for assigned in self.orders if assigned is not order]
        self.state = STATE_IDLE
        self.special_case = False
        logger.info(
            "Rider %d delivered order %d at tick %d",
            self.rider_id,
            order.id,
            self._now(),
        )

    def reset_after_error(self) -> None:
        """Restore a consistent state after an unexpected exception."""
        self.state = STATE_IDLE if self.active_order() is None else self.state
        self.special_case = False
        logger.warning("Rider %d state reset after error", self.rider_id)
