"""Rider model: state machine, street-based movement and event logging."""

from __future__ import annotations

import logging
from typing import Any, Optional

from order_model import (
    ASSIGNED,
    COMPLETED,
    DELIVERING,
    PENDING,
    PICKING_UP,
    Order,
    current_time,
)
from path_planner import PathPlanner, Route

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_SPEED = 10
# Riders are spawned on a road: the grid-cell centre of the cell at (400, 400),
# i.e. (400 // 100) * 100 + 50 = 450 on both axes. Integer-hundred points are
# restaurant/customer locations, so the spawn point must not be one of them.
START_X = 450
START_Y = 450


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Orders are assigned by appending them to ``orders``. The rider picks up
    the next assigned order whenever it is idle and drives to the restaurant,
    then to the customer. Completed orders remain in ``orders`` as history.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Units moved per tick.
        state: STATE_IDLE, STATE_PICKING_UP or STATE_DELIVERING.
        orders: All orders ever assigned (including completed ones).
        special_case: True while following a straight (same row/column) move.
        log: Status-change records with keys "event" and "order_id".
    """

    def __init__(self, rider_id: int, x: int = START_X, y: int = START_Y,
                 speed: int = DEFAULT_SPEED) -> None:
        """Create a rider at (x, y) and log its spawn event.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (default 450, a road point).
            y: Initial y coordinate (default 450, a road point).
            speed: Units per tick (default 10).
        """
        self.rider_id: int = int(rider_id)
        self.x: int = int(x)
        self.y: int = int(y)
        self.speed: int = int(speed)
        self.state: int = STATE_IDLE
        self.orders: list[Order] = []
        self.special_case: bool = False
        self.route: Optional[Route] = None
        self.current_order: Optional[Order] = None
        self.distance_travelled: int = 0
        self.log: list[dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #
    @property
    def location(self) -> tuple[int, int]:
        """Current (x, y) position."""
        return (self.x, self.y)

    @property
    def position(self) -> tuple[int, int]:
        """Alias of ``location``: current (x, y) position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def active_orders(self) -> list[Order]:
        """Return orders that are not yet completed."""
        return [order for order in self.orders if order.status != COMPLETED]

    def is_idle(self) -> bool:
        """True when the rider is idle and has no unfinished orders."""
        return self.state == STATE_IDLE and not self.active_orders()

    # ------------------------------------------------------------------ #
    # Simulation
    # ------------------------------------------------------------------ #
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the state transitions:
        Idle -> Picking Up (order accepted), Picking Up -> Delivering
        (restaurant reached), Delivering -> Idle or Picking Up (delivered).
        """
        budget = self.speed
        if self.state == STATE_IDLE:
            nxt = self._next_assigned_order()
            if nxt is None:
                return
            self._accept_order(nxt)

        while self.state != STATE_IDLE and self.route is not None:
            target = self.route.current_target()
            if target is None:
                self._on_arrival()
                continue
            if budget <= 0:
                break
            budget = self._step_towards(target, budget)
            if self.location == target:
                self.route.advance()

    def recover(self) -> None:
        """Reset the rider to a consistent idle state after an exception.

        An unfinished current order is returned to the ASSIGNED status so it
        will be picked up again from the start.
        """
        order = self.current_order
        if order is not None and order.status != COMPLETED:
            order.status = ASSIGNED
        self.current_order = None
        self.route = None
        self.state = STATE_IDLE
        self.special_case = False
        self._record("recovered", order.id if order is not None else None)
        logger.warning("Rider %d recovered to idle state", self.rider_id)

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _record(self, event: str, order_id: int | None) -> None:
        """Append a status-change record to the log."""
        entry = {
            "time": current_time(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "state": self.state,
            "location": [self.x, self.y],
        }
        self.log.append(entry)
        logger.debug("Rider %d event=%s order=%s at (%d, %d)",
                     self.rider_id, event, order_id, self.x, self.y)

    def _next_assigned_order(self) -> Order | None:
        """Return the first order that has not been started yet."""
        for order in self.orders:
            if order.status in (PENDING, ASSIGNED):
                return order
        return None

    def _accept_order(self, order: Order) -> None:
        """Start serving ``order``: enter the picking-up state."""
        if order.start_time is None:
            order.start_time = current_time()
        order.rider_id = self.rider_id
        order.status = PICKING_UP
        self.current_order = order
        self.state = STATE_PICKING_UP
        self._set_route(order.res_pos)
        self._record("accepted_order", order.id)

    def _set_route(self, goal: tuple[int, int]) -> None:
        """Plan a route from the current position to ``goal``."""
        start = self.location
        self.route = self._planner.plan(start, goal)
        self.special_case = self._planner.is_straight(start, goal)

    def _on_arrival(self) -> None:
        """Handle reaching the final waypoint of the current leg."""
        order = self.current_order
        if order is None:
            self.state = STATE_IDLE
            self.route = None
            return

        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = DELIVERING
            order.pickup_time = current_time()
            self._set_route(order.cus_pos)
            self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            order.mark_completed(current_time())
            self._record("delivered_to_customer", order.id)
            self.current_order = None
            self.route = None
            self.special_case = False
            nxt = self._next_assigned_order()
            if nxt is not None:
                self._accept_order(nxt)
            else:
                self.state = STATE_IDLE

    def _step_towards(self, target: tuple[int, int], budget: int) -> int:
        """Move along the axis-aligned segment towards ``target``.

        Args:
            target: Waypoint to approach.
            budget: Remaining movement units for this tick.

        Returns:
            Remaining movement units after this step.
        """
        tx, ty = target
        dx = tx - self.x
        if dx and budget > 0:
            step = min(budget, abs(dx))
            self.x += step if dx > 0 else -step
            budget -= step
            self.distance_travelled += step
        dy = ty - self.y
        if dy and budget > 0:
            step = min(budget, abs(dy))
            self.y += step if dy > 0 else -step
            budget -= step
            self.distance_travelled += step
        return budget
