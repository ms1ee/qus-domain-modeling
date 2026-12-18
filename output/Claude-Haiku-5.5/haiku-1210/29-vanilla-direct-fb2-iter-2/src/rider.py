"""Rider model: state machine, movement along streets, and event log.

State machine:
    Idle (0) -> Picking Up (1) when an order is assigned.
    Picking Up (1) -> Delivering (2) on arrival at the restaurant.
    Delivering (2) -> Idle (0) on delivery (or -> Picking Up (1) if more
    orders remain, for multi-destination routing).

Movement advances ``speed`` units per tick along a waypoint path. Leftover
movement budget is carried over when the rider reaches a target within a
tick, so travel time matches distance divided by speed. Every waypoint leg is
axis-aligned and each rider moves unconditionally towards its current target,
so riders never wait on each other and no deadlock can arise from movement.
"""

from __future__ import annotations

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Set, Tuple

import globalvar
from path_planner import PathPlanner

if TYPE_CHECKING:  # pragma: no cover
    from order_model import Order

logger = logging.getLogger(__name__)

RIDER_SPEED = 10
SPAWN_X = 435
SPAWN_Y = 385
GRID_MAX = 800

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "Idle",
    STATE_PICKING_UP: "Picking Up",
    STATE_DELIVERING: "Delivering",
}


class Rider:
    """A delivery rider that picks up and delivers orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in units.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders (the first one is the active order).
        special_case: True while the rider is directly above or below its
            current target (same x, different y) and has not arrived yet.
        path: Remaining waypoints to the current target.
        log: Chronological list of event dictionaries with keys
            "event", "order_id", "tick", "x", "y", "state", "rider_id".
        delivered_count: Number of orders this rider has completed.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the spawn point on a road, idle.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id: int = int(rider_id)
        self.x: int = SPAWN_X
        self.y: int = SPAWN_Y
        self.speed: int = RIDER_SPEED
        self.state: int = STATE_IDLE
        self.orders: List["Order"] = []
        self.special_case: bool = False
        self.path: List[Tuple[int, int]] = []
        self.log: List[Dict[str, Any]] = []
        self.delivered_count: int = 0
        self._accepted_ids: Set[int] = set()
        self._log("spawn", None)

    # ------------------------------------------------------------------ #
    # Logging helpers
    # ------------------------------------------------------------------ #
    def _log(self, event: str, order_id: Optional[int]) -> None:
        """Append an event record to the rider's history.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": int(globalvar.get_value("tick", 0)),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)

    # ------------------------------------------------------------------ #
    # Order handling
    # ------------------------------------------------------------------ #
    def refresh_orders(self) -> None:
        """Register newly assigned orders and start pickup if idle.

        Logs an "accepted_order" event for each order not seen before. If the
        rider was idle and has orders, it transitions to Picking Up and plans
        a route to the first order's restaurant.
        """
        for order in self.orders:
            if order.id not in self._accepted_ids:
                self._accepted_ids.add(order.id)
                self._log("accepted_order", order.id)
        if self.state == STATE_IDLE and self.orders:
            self.state = STATE_PICKING_UP
            self._plan_to(self.orders[0].res_pos)

    # ------------------------------------------------------------------ #
    # Movement
    # ------------------------------------------------------------------ #
    def move(self) -> None:
        """Advance the rider by one tick.

        Registers new orders, then spends the tick's movement budget
        (``speed`` units) along the path. When a target is reached, the
        arrival transition is applied and any leftover budget is spent on the
        next leg within the same tick. The ``special_case`` flag is refreshed
        after movement.
        """
        if self.state != STATE_IDLE and not self.orders:
            self.sanitize()
        self.refresh_orders()
        if self.state == STATE_IDLE:
            self.special_case = False
            return
        budget = self.speed
        while True:
            budget = self._advance(budget)
            if self.path or self.state == STATE_IDLE:
                break
            self._on_arrival()
            if self.state == STATE_IDLE:
                break
        self._update_special_case()

    def _advance(self, budget: int) -> int:
        """Move along the waypoint path using up to ``budget`` units.

        Each leg is axis-aligned, so movement is performed along x first and
        then along y within the remaining budget.

        Args:
            budget: Movement units available this tick.

        Returns:
            Unused movement units (0 if the budget was fully spent).
        """
        remaining = budget
        while remaining > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx == 0 and dy == 0:
                self.path.pop(0)
                continue
            move_x = min(remaining, abs(dx))
            if dx:
                self.x += move_x if dx > 0 else -move_x
            remaining -= move_x
            dy = ty - self.y
            move_y = min(remaining, abs(dy))
            if dy:
                self.y += move_y if dy > 0 else -move_y
            remaining -= move_y
            if self.x == tx and self.y == ty:
                self.path.pop(0)
        return remaining

    def _current_target(self) -> Optional[Tuple[int, int]]:
        """Return the active target: restaurant or customer, or None.

        Returns:
            (x, y) of the current target, or None when idle or no order.
        """
        if not self.orders or self.state == STATE_IDLE:
            return None
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            return order.res_pos
        return order.cus_pos

    def _update_special_case(self) -> None:
        """Set ``special_case`` from the current position and target.

        True when the rider shares the target's x coordinate but is not yet at
        the target, i.e. it is directly above or below it.
        """
        target = self._current_target()
        if target is None:
            self.special_case = False
            return
        tx, ty = target
        self.special_case = self.x == tx and self.y != ty

    def _plan_to(self, goal: Tuple[int, int]) -> None:
        """Plan a path from the current position to ``goal``.

        Args:
            goal: Target (x, y).
        """
        self.path = PathPlanner.plan((self.x, self.y), goal)
        self.special_case = self.x == goal[0] and self.y != goal[1]

    def _on_arrival(self) -> None:
        """Handle reaching the current target (restaurant or customer)."""
        if not self.orders:
            self.sanitize()
            return
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self._log("arrived_at_merchant", order.id)
            self._plan_to(order.cus_pos)
        elif self.state == STATE_DELIVERING:
            self.orders.pop(0)
            order.complete(int(globalvar.get_value("tick", 0)))
            self.delivered_count += 1
            self._log("delivered_to_customer", order.id)
            if self.orders:
                self.state = STATE_PICKING_UP
                self._plan_to(self.orders[0].res_pos)
            else:
                self.state = STATE_IDLE
                self.path = []
                self.special_case = False

    # ------------------------------------------------------------------ #
    # Consistency and serialisation
    # ------------------------------------------------------------------ #
    def sanitize(self) -> List[str]:
        """Repair inconsistent internal state.

        Returns:
            Human-readable list of the repairs that were performed.
        """
        fixes: List[str] = []
        completed = [o for o in self.orders if o.status == "completed"]
        if completed:
            self.orders = [o for o in self.orders if o.status != "completed"]
            fixes.append(f"removed {len(completed)} completed order(s)")
        if self.state not in STATE_NAMES:
            self.state = STATE_IDLE
            fixes.append("reset invalid state to idle")
        if not self.orders and self.state != STATE_IDLE:
            self.state = STATE_IDLE
            self.path = []
            self.special_case = False
            fixes.append("reset to idle without orders")
        if self.orders and self.state == STATE_IDLE:
            self.refresh_orders()
            fixes.append("resumed pickup for queued order")
        clamped_x = min(max(self.x, 0), GRID_MAX)
        clamped_y = min(max(self.y, 0), GRID_MAX)
        if (clamped_x, clamped_y) != (self.x, self.y):
            self.x, self.y = clamped_x, clamped_y
            fixes.append("clamped position to map")
        if fixes:
            logger.warning("Rider %d repaired: %s", self.rider_id, "; ".join(fixes))
        return fixes

    def status_label(self) -> str:
        """Return the human-readable state name.

        Returns:
            "Idle", "Picking Up" or "Delivering".
        """
        return STATE_NAMES.get(self.state, "Unknown")

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider.

        Returns:
            Dictionary with rider attributes and event log.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
            "delivered_count": self.delivered_count,
            "log": list(self.log),
        }
