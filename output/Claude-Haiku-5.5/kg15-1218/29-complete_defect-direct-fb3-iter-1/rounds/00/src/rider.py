"""Rider model: state transitions, movement along streets and event logging.

Rider states:
    0 (idle)        - available for new orders.
    1 (picking up)  - en route to the restaurant.
    2 (delivering)  - en route to the customer.

Each call to :meth:`Rider.move` advances the rider by one tick. Events are
recorded in ``rider.log`` as dictionaries with at least the keys ``"event"``
and ``"order_id"``.
"""

from __future__ import annotations

import logging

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

DEFAULT_SPEED = 50
SPAWN_POSITION = (50, 50)
ORDER_FEE = 100
MAX_WAIT_TICKS = 2


class Rider:
    """A delivery rider that moves on the grid and works through its orders."""

    def __init__(self, rider_id: int, speed: int = DEFAULT_SPEED) -> None:
        """Create a rider at the spawn position in the idle state.

        Args:
            rider_id: Unique identifier assigned by the system.
            speed: Movement speed in units per tick (positive integer).

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if int(speed) <= 0:
            raise ValueError("rider speed must be a positive integer")
        self.rider_id = int(rider_id)
        self.x, self.y = SPAWN_POSITION
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders: list = []
        self.special_case = False
        self.route: list[tuple[int, int]] = []
        self.wait_ticks = 0
        self.distance_travelled = 0
        self.log: list[dict] = []
        self._log("spawn", None)

    @property
    def position(self) -> tuple[int, int]:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _log(self, event: str, order_id) -> None:
        """Append an event entry to the rider log.

        Args:
            event: Event name (e.g. ``"accepted_order"``).
            order_id: Related order ID, or None.
        """
        self.log.append(
            {
                "tick": globalvar.get_value("tick", 0),
                "event": event,
                "order_id": order_id,
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
                "speed": self.speed,
            }
        )

    def _target_for(self, order) -> tuple[int, int]:
        """Return the destination for the current phase of ``order``.

        Args:
            order: The order being executed.

        Returns:
            Restaurant position while picking up, otherwise customer position.
        """
        if self.state == STATE_PICKING_UP:
            return order.res_pos
        return order.cus_pos

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the idle → picking up transition when an order is waiting,
        movement toward the current target, the picking up → delivering
        transition on reaching the restaurant and the delivering → idle
        transition on reaching the customer.
        """
        if not self.orders:
            self.state = STATE_IDLE
            self.route = []
            self.special_case = False
            self.wait_ticks = 0
            return

        order = self.orders[0]
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            self.route = []
            self.wait_ticks = 0
            order.mark_status("picking_up")
            self._log("accepted_order", order.id)

        target = self._target_for(order)
        if not self.route and self.position != target:
            self.route = PathPlanner.plan(self.position, target)

        moved = self._advance(self.speed)
        if moved:
            order.distance_travelled += moved
            self.distance_travelled += moved

        if not self.route and self.position == target:
            self._on_arrival(order)

    def _advance(self, budget: int) -> int:
        """Spend up to ``budget`` movement units along the planned route.

        A rider waits (sets ``special_case``) for up to ``MAX_WAIT_TICKS``
        ticks when the next waypoint is occupied by another busy rider, which
        avoids head-on conflicts. After waiting, it proceeds so that
        deadlocks cannot persist.

        Args:
            budget: Movement units available this tick.

        Returns:
            Number of units actually travelled.
        """
        travelled = 0
        self.special_case = False
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx == 0 and dy == 0:
                self.route.pop(0)
                continue
            if self._is_blocked(tx, ty) and self.wait_ticks < MAX_WAIT_TICKS:
                self.wait_ticks += 1
                self.special_case = True
                break
            self.wait_ticks = 0
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            travelled += step
        return travelled

    def _is_blocked(self, tx: int, ty: int) -> bool:
        """Return True if another rider with orders occupies ``(tx, ty)``.

        Args:
            tx: Target X coordinate.
            ty: Target Y coordinate.

        Returns:
            True when a conflicting rider is at the waypoint.
        """
        for other in globalvar.get_value("riders", []):
            if other is self:
                continue
            if other.orders and (other.x, other.y) == (tx, ty):
                return True
        return False

    def _on_arrival(self, order) -> None:
        """Handle reaching the current target.

        Args:
            order: The order whose target was reached.
        """
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.mark_status("delivering")
            order.mark_picked_up(globalvar.get_value("tick", 0))
            self._log("arrived_at_merchant", order.id)
            self.route = PathPlanner.plan(self.position, order.cus_pos)
        elif self.state == STATE_DELIVERING:
            order.complete(globalvar.get_value("tick", 0))
            self._log("delivered_to_customer", order.id)
            globalvar.set_value("funds", globalvar.get_value("funds", 0) + ORDER_FEE)
            self.orders.pop(0)
            self.state = STATE_IDLE
            self.route = []
            self.special_case = False
            self.wait_ticks = 0
