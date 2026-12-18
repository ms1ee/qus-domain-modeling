"""Rider model: movement, state machine, and delivery log.

Rider states:
    0 = IDLE (available for new orders)
    1 = PICKING_UP (en route to the restaurant)
    2 = DELIVERING (en route to the customer)

State transitions:
    IDLE -> PICKING_UP      when an order is assigned (logged as "accepted_order")
    PICKING_UP -> DELIVERING on reaching the restaurant ("arrived_at_merchant")
    DELIVERING -> PICKING_UP on completing a delivery ("delivered_to_customer"),
                             or -> IDLE when no active orders remain.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from pathplanner import PathPlanner

logger = logging.getLogger(__name__)

# Initial rider attributes (PRD 2.1 recruitment): location (400, 400),
# speed 10 units/tick, state 0 (idle).
RIDER_SPEED = 10
START_X = 400
START_Y = 400

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

Point = Tuple[int, int]


def _current_tick() -> int:
    """Return the current simulation tick from the global store."""
    value = globalvar.get_value("current_tick")
    return int(value) if value is not None else 0


class Rider:
    """A delivery rider that moves along streets and serves assigned orders.

    An order is assigned to a rider by appending it to ``rider.orders``.
    Calling :meth:`move` advances simulated time by one tick and performs one
    simulation step (movement plus any state transition).

    Attributes:
        rider_id: Unique identifier of the rider.
        x: Current X coordinate (0-800).
        y: Current Y coordinate (0-800).
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        special_case: True while moving in a straight line (directly above,
            below, left or right of the target).
        orders: All orders ever assigned to this rider (completed orders are
            kept as delivery history).
        log: Status change records. Each entry is a dict with keys
            ``"event"`` and ``"order_id"`` plus ``"tick"``, ``"x"``, ``"y"``
            and ``"state"``.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the start position (400, 400).

        Args:
            rider_id: Unique identifier of the rider.
        """
        self.rider_id = int(rider_id)
        self.x = START_X
        self.y = START_Y
        self.speed = RIDER_SPEED
        self.state = IDLE
        self.special_case = False
        self.orders: List[Any] = []
        self.log: List[Dict[str, Any]] = []
        self._path: Optional[List[Point]] = None
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    def active_orders(self) -> List[Any]:
        """Return orders that are not yet completed, in assignment order."""
        return [order for order in self.orders if order.status != "completed"]

    def active_order_count(self) -> int:
        """Return the number of orders not yet completed."""
        return len(self.active_orders())

    def current_order(self) -> Optional[Any]:
        """Return the order currently being served, or None."""
        active = self.active_orders()
        return active[0] if active else None

    def is_idle(self) -> bool:
        """Return True if the rider is idle and has no active orders."""
        return self.state == IDLE and not self.active_orders()

    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance simulated time by one tick and perform one rider step.

        The global clock is incremented by one, then the rider moves up to
        ``speed`` units along its route and any resulting state transition
        is performed and logged.
        """
        globalvar.set_value("current_tick", _current_tick() + 1)
        self._step()

    def _step(self) -> None:
        """Perform one simulation step without advancing the clock.

        Used by :meth:`move` and by the system-level tick, which advances the
        clock once for all riders.
        """
        order = self.current_order()
        if order is None:
            if self.state != IDLE:
                self.state = IDLE
                self._path = None
            self.special_case = False
            return

        if self.state == IDLE:
            self.state = PICKING_UP
            order.status = "picking_up"
            self._path = None
            self._record("accepted_order", order.id)

        if self.state == PICKING_UP:
            if self._move_toward(order.res_pos):
                self.state = DELIVERING
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id)
            return

        if self.state == DELIVERING:
            if self._move_toward(order.cus_pos):
                order.complete(_current_tick())
                self._record("delivered_to_customer", order.id)
                self.special_case = False
                next_order = self.current_order()
                if next_order is not None:
                    self.state = PICKING_UP
                    next_order.status = "picking_up"
                else:
                    self.state = IDLE

    def recover(self) -> None:
        """Restore a consistent state after an unexpected error.

        Clears the cached route and reconciles the state with the rider's
        active orders.
        """
        self._path = None
        order = self.current_order()
        if order is None:
            self.state = IDLE
            self.special_case = False
        elif self.state == IDLE:
            self.state = PICKING_UP
            order.status = "picking_up"
        logger.warning("Rider #%d recovered to state %s", self.rider_id, self.state_name())

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status change record to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider #%d: %s (order %s)", self.rider_id, event, order_id)

    def _move_toward(self, target: Point) -> bool:
        """Move one tick toward ``target``.

        Returns:
            True if the rider has arrived at ``target`` after this tick.
        """
        if self._path is None:
            self._path = self._planner.plan(self.position(), target)
            self.special_case = self._is_straight(self.position(), target)
        self._travel(self.speed)
        if self._path:
            return False
        self._path = None
        self.special_case = False
        return True

    def _travel(self, budget: int) -> None:
        """Consume up to ``budget`` units of movement along the cached path.

        Every path segment is axis-aligned, so the rider moves along one axis
        per step.
        """
        while budget > 0 and self._path:
            target_x, target_y = self._path[0]
            dx = target_x - self.x
            dy = target_y - self.y
            if dx != 0:
                step = min(abs(dx), budget)
                self.x += step if dx > 0 else -step
            elif dy != 0:
                step = min(abs(dy), budget)
                self.y += step if dy > 0 else -step
            else:
                self._path.pop(0)
                continue
            budget -= step
            if (self.x, self.y) == (target_x, target_y):
                self._path.pop(0)

    @staticmethod
    def _is_straight(start: Point, goal: Point) -> bool:
        """Return True if start and goal share an X or Y coordinate."""
        return start[0] == goal[0] or start[1] == goal[1]
