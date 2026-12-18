"""Rider entity: state machine, movement and order execution.

Rider state transitions:
    Idle (0) -> Picking Up (1) when an order becomes the current order.
    Picking Up (1) -> Delivering (2) when the restaurant is reached.
    Delivering (2) -> Idle (0) when the customer is reached.
"""

import logging
from typing import Any, Dict, List, Optional, Set

import globalvar
from config import RIDER_SPAWN_POSITION, settings
from order_model import Order
from path_planner import PathPlanner, Point

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves on the grid and executes assigned orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first element is the current order.
        special_case: True while moving directly toward an aligned target.
        log: Status-change records with keys event, order_id, tick, rider_id,
            x, y and state.
    """

    def __init__(
        self,
        rider_id: int,
        x: Optional[int] = None,
        y: Optional[int] = None,
        speed: Optional[int] = None,
    ) -> None:
        """Create a rider in the idle state.

        Args:
            rider_id: Unique rider identifier.
            x: Optional starting X; defaults to the spawn position.
            y: Optional starting Y; defaults to the spawn position.
            speed: Optional speed in units per tick; defaults to settings.

        Raises:
            ValueError: If the speed is not positive.
        """
        self.rider_id = rider_id
        spawn_x, spawn_y = RIDER_SPAWN_POSITION
        self.x = spawn_x if x is None else int(x)
        self.y = spawn_y if y is None else int(y)
        self.speed = int(settings["rider_speed"]) if speed is None else int(speed)
        if self.speed <= 0:
            raise ValueError("Rider speed must be positive")
        self.state = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._route: List[Point] = []
        self._route_target: Optional[Point] = None
        self._stall_ticks = 0
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Return the current (x, y) position."""
        return (self.x, self.y)

    def current_order(self) -> Optional[Order]:
        """Return the order being executed, or None when no orders are assigned."""
        return self.orders[0] if self.orders else None

    def move(self, occupied: Optional[Set[Point]] = None) -> None:
        """Advance the rider by one tick.

        Moves up to ``speed`` units toward the current target, handling
        arrival at the restaurant and at the customer, state transitions and
        log entries. A rider whose next cell is held by another rider waits
        for up to ``max_stall_ticks`` ticks to avoid path conflicts.

        Args:
            occupied: Positions of other riders at the start of the tick.
        """
        budget = self.speed
        while True:
            order = self.current_order()
            if order is None:
                self._become_idle()
                return
            if self.state == STATE_IDLE:
                self.state = STATE_PICKING_UP
                order.status = "picking_up"
                self._clear_route()
                self._record("accepted_order", order.id)
            target = self._target_for(order)
            if self.position == target:
                self._arrive(order)
                continue
            if budget <= 0:
                return
            if self._route_target != target or not self._route:
                self._route = _PLANNER.plan(self.position, target)
                self._route_target = target
                self.special_case = PathPlanner.is_special_case(self.position, target)
                if not self._route:
                    logger.error("Rider #%d could not plan a route to %s", self.rider_id, target)
                    return
            next_point = self._route[0]
            if (
                occupied
                and next_point in occupied
                and self._stall_ticks < int(settings["max_stall_ticks"])
            ):
                self._stall_ticks += 1
                return
            self._stall_ticks = 0
            self.x, self.y = next_point
            self._route.pop(0)
            budget -= 1

    def _target_for(self, order: Order) -> Point:
        """Return the destination for the current phase of ``order``."""
        if self.state == STATE_PICKING_UP:
            return order.res_pos
        return order.cus_pos

    def _arrive(self, order: Order) -> None:
        """Handle arrival at the restaurant or the customer."""
        tick = int(globalvar.get_value("tick", 0))
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.mark_picked_up(tick)
            self._clear_route()
            self._record("arrived_at_merchant", order.id)
        else:
            self.orders.remove(order)
            order.complete(tick)
            self.state = STATE_IDLE
            self._clear_route()
            self._credit_delivery()
            self._record("delivered_to_customer", order.id)

    def _become_idle(self) -> None:
        """Reset to the idle state when no orders remain."""
        self.state = STATE_IDLE
        self.special_case = False
        self._clear_route()

    def _clear_route(self) -> None:
        """Forget the planned route so it is recomputed on the next move."""
        self._route = []
        self._route_target = None
        self._stall_ticks = 0

    @staticmethod
    def _credit_delivery() -> None:
        """Credit the delivery fee to system funds."""
        funds = int(globalvar.get_value("funds", 0))
        globalvar.set_value("funds", funds + int(settings["delivery_fee"]))

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change record to the rider log.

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
        logger.info(
            "Rider #%d event=%s order=%s at (%d,%d)",
            self.rider_id, event, order_id, self.x, self.y,
        )
