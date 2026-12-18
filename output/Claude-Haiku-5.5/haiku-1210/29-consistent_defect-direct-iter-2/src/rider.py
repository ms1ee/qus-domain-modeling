"""Rider entity: state machine, movement and event logging."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

RIDER_SPEED = 20
START_POSITION = (400, 400)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

MAX_WAIT_TICKS = 3


def _now() -> int:
    """Return the current simulated time.

    Returns:
        The current tick count stored in the global variables.
    """
    return globalvar.get_value("time") or 0


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    State transitions:
        Idle (0) -> Picking Up (1) when an order is accepted.
        Picking Up (1) -> Delivering (2) on arrival at the restaurant.
        Delivering (2) -> Picking Up (1) on delivery if more orders remain,
        otherwise Delivering (2) -> Idle (0).

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement distance per tick (20 units).
        state: Current state enum value (0, 1 or 2).
        orders: All orders assigned to this rider, including completed ones.
        special_case: True while moving directly above/below the target.
        wait_ticks: Consecutive ticks spent blocked by another rider.
        log: Chronological list of status-change records (dicts).
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the start position in the idle state.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = rider_id
        self.x, self.y = START_POSITION
        self.speed = RIDER_SPEED
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.wait_ticks = 0
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    @property
    def position(self) -> Tuple[int, int]:
        """Return the current position as (x, y)."""
        return (self.x, self.y)

    def active_orders(self) -> List[Any]:
        """Return orders that have not been completed yet, in FIFO order."""
        return [o for o in self.orders if o.status != "completed"]

    def current_order(self) -> Optional[Any]:
        """Return the order the rider is currently serving, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def is_idle(self) -> bool:
        """Return True if the rider is idle and has no active orders."""
        return self.state == STATE_IDLE and not self.active_orders()

    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def add_order(self, order: Any) -> None:
        """Assign an order to this rider by appending it to the order list.

        Args:
            order: Order instance to assign.
        """
        self.orders.append(order)
        order.assign_to(self.rider_id)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change record to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID, or None.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": _now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _other_positions(self) -> List[Tuple[int, int]]:
        """Return positions of all other riders in the system."""
        riders = globalvar.get_value("riders") or []
        return [r.position for r in riders if r is not self]

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles state transitions, movement along the street grid, arrival
        detection and order completion.
        """
        order = self.current_order()
        if order is None:
            if self.state != STATE_IDLE:
                self.state = STATE_IDLE
            self.special_case = False
            self.wait_ticks = 0
            return

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            order.status = "picking_up"
            self._record("accepted_order", order.id)

        target = order.res_pos if self.state == STATE_PICKING_UP else order.cus_pos
        if self.position != target:
            self._advance(target)

        if self.position == target:
            self._on_arrival(order)

    def _advance(self, target: Tuple[int, int]) -> None:
        """Move one tick towards ``target`` while avoiding other riders.

        Args:
            target: Destination point as (x, y).
        """
        allow_block = self.wait_ticks >= MAX_WAIT_TICKS
        new_x, new_y, special = self._planner.next_position(
            self.x, self.y, target, self.speed,
            occupied=self._other_positions(),
            allow_block=allow_block,
        )
        moved = (new_x, new_y) != (self.x, self.y)
        self.x, self.y = new_x, new_y
        self.special_case = special
        self.wait_ticks = 0 if moved else self.wait_ticks + 1

    def _on_arrival(self, order: Any) -> None:
        """Process arrival at the restaurant or the customer.

        Args:
            order: The order currently being served.
        """
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self.wait_ticks = 0
            self._record("arrived_at_merchant", order.id)
        else:
            order.mark_completed(_now())
            self._record("delivered_to_customer", order.id)
            self.special_case = False
            self.wait_ticks = 0
            self.state = STATE_PICKING_UP if self.active_orders() else STATE_IDLE
            logger.info("Rider %s completed order %s", self.rider_id, order.id)
