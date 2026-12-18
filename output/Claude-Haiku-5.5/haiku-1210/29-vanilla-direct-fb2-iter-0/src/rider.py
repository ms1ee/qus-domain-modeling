"""Rider model: state transitions, movement and order handling.

Rider lifecycle for each order:
    Idle (0) -> Picking Up (1) on acceptance (log "accepted_order"),
    Picking Up (1) -> Delivering (2) on reaching the restaurant
        (log "arrived_at_merchant"),
    Delivering (2) -> Idle (0) on reaching the customer
        (log "delivered_to_customer").

An order is assigned to a rider by appending it to ``rider.orders``. Orders
that are still ``pending`` or ``assigned`` in the rider's list are accepted
when the rider is idle. The movement target always follows from the rider's
state: the restaurant while picking up, the customer while delivering.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import (
    ORDER_ASSIGNED,
    ORDER_COMPLETED,
    ORDER_DELIVERING,
    ORDER_PENDING,
    ORDER_PICKING_UP,
    Order,
)
from path_planner import PathPlanner, Point

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Orders assigned to this rider (queued in order of assignment).
        special_case: Flag set while following a straight-line special case.
        path: Remaining waypoints for the current leg.
        log: Chronological list of status change records (dicts).
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the initial location.

        Args:
            rider_id: Unique rider identifier.
        """
        start_x, start_y = globalvar.get_value("rider_start", (435, 385))
        self.rider_id = int(rider_id)
        self.x = int(start_x)
        self.y = int(start_y)
        self.speed = int(globalvar.get_value("rider_speed", 10))
        self.state = IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.path: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def current_order(self) -> Optional[Order]:
        """The order the rider is currently working on, if any.

        Prefers an order whose status matches activity; otherwise falls back to
        the first unfinished order while the rider is not idle.
        """
        for order in self.orders:
            if order.status in (ORDER_PICKING_UP, ORDER_DELIVERING):
                return order
        if self.state != IDLE:
            for order in self.orders:
                if order.status != ORDER_COMPLETED:
                    return order
        return None

    def _target(self) -> Optional[Point]:
        """Return the destination for the current state, or None when idle."""
        order = self.current_order
        if order is None or self.state == IDLE:
            return None
        if self.state == PICKING_UP:
            return order.res_pos
        return order.cus_pos

    def _next_assigned_order(self) -> Optional[Order]:
        """Return the first queued order waiting to be accepted.

        Orders appended directly to ``orders`` may still be ``pending``; they
        count as assigned to this rider.
        """
        for order in self.orders:
            if order.status in (ORDER_ASSIGNED, ORDER_PENDING):
                return order
        return None

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status change record to the rider log.

        Args:
            event: Event name.
            order_id: Related order ID, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": int(globalvar.get_value("tick", 0)),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "state_name": self.state_name,
        }
        self.log.append(entry)
        logger.info("rider=%d event=%s order=%s t=%s pos=(%d,%d)",
                    self.rider_id, event, order_id, entry["time"], self.x, self.y)

    def _accept_order(self, order: Order) -> None:
        """Transition Idle -> Picking Up for the given order.

        Args:
            order: The assigned order being accepted.
        """
        if order.status == ORDER_PENDING:
            order.assign_to(self.rider_id)
        order.rider_id = self.rider_id
        self.state = PICKING_UP
        order.mark_picking_up()
        self.path = self._planner.plan(self.position, order.res_pos)
        self.special_case = self._planner.is_special_case(self.position, order.res_pos)
        self._record("accepted_order", order.id)

    def _on_destination_reached(self) -> None:
        """Handle arrival at the current state's destination.

        Picking Up arrival moves the rider to Delivering and plans the route to
        the customer. Delivering arrival completes the order and returns the
        rider to Idle.
        """
        tick = int(globalvar.get_value("tick", 0))
        order = self.current_order
        if order is None:
            self.state = IDLE
            self.path = []
            return

        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.mark_delivering()
            self.path = self._planner.plan(self.position, order.cus_pos)
            self.special_case = self._planner.is_special_case(self.position, order.cus_pos)
            self._record("arrived_at_merchant", order.id)
        elif self.state == DELIVERING:
            order.complete(tick)
            if order in self.orders:
                self.orders.remove(order)
            self.state = IDLE
            self.path = []
            self.special_case = False
            self._record("delivered_to_customer", order.id)

    def _advance_along_path(self, budget: int) -> int:
        """Move along the current path using up to ``budget`` units.

        Args:
            budget: Movement units available this tick.

        Returns:
            Units left unused after the path was consumed or the budget ran out.
        """
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = tx, ty
                budget -= dist
                self.path.pop(0)
            else:
                if dx != 0:
                    self.x += budget if dx > 0 else -budget
                else:
                    self.y += budget if dy > 0 else -budget
                budget = 0
        return budget

    def move(self) -> None:
        """Advance the rider by one tick.

        The rider spends its full ``speed`` budget each tick. When the path to
        the current destination is consumed, the rider checks whether it is at
        the destination (triggering a state transition) or replans toward it.
        Leftover budget carries across legs within the same tick. Idle riders
        accept the next queued order.
        """
        budget = self.speed
        while budget > 0:
            if not self.path:
                if self.state == IDLE:
                    next_order = self._next_assigned_order()
                    if next_order is None:
                        break
                    self._accept_order(next_order)
                    continue

                target = self._target()
                if target is None:
                    self.state = IDLE
                    self.path = []
                    continue
                if self.position != target:
                    self.path = self._planner.plan(self.position, target)
                    continue
                self._on_destination_reached()
                continue
            budget = self._advance_along_path(budget)
