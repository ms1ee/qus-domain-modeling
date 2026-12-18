"""Rider model: state machine, movement and status logging."""

import logging
from typing import Dict, List, Optional

import config
import globalvar
from path_planner import (
    PathPlanner,
    Point,
    clamp_coordinate,
    manhattan,
    to_cell_center,
)

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


class Position(tuple):
    """An (x, y) tuple that can also be called to return itself.

    This lets ``rider.position`` be used both as a value (``== (x, y)``,
    indexing, unpacking) and as a method-style accessor
    (``rider.position()``).
    """

    def __call__(self) -> "Position":
        """Return this position."""
        return self


class Rider:
    """A delivery rider that moves on the grid and serves assigned orders.

    Orders are assigned by appending them to ``rider.orders``. The first
    order in the list is the active one. ``move()`` advances the rider by
    one tick, performs state transitions and writes log entries.

    Log entries are dictionaries with at least the keys ``"event"`` and
    ``"order_id"``. Events: ``"spawn"``, ``"accepted_order"``,
    ``"arrived_at_merchant"``, ``"delivered_to_customer"``.
    """

    def __init__(
        self,
        rider_id: int,
        x: Optional[int] = None,
        y: Optional[int] = None,
        speed: Optional[int] = None,
    ) -> None:
        """Create a rider in the idle state and log its spawn.

        Args:
            rider_id: Unique identifier assigned by the system.
            x: Initial x coordinate. Abnormal values are normalised into the
                map range and converted to the center of their grid cell.
                Defaults to the center of the origin grid cell (50).
            y: Initial y coordinate. Same handling as ``x``.
            speed: Movement speed in units per tick. Defaults to the
                configured ``rider_speed``.
        """
        self.rider_id: int = rider_id
        self.x: int = self._normalise(x)
        self.y: int = self._normalise(y)
        self.speed: int = speed if speed is not None else config.get("rider_speed")
        self.state: int = STATE_IDLE
        self.orders: list = []
        self.special_case: bool = False
        self.log: List[Dict] = []
        self._planner = PathPlanner(avoid_conflicts=config.get("avoid_conflicts"))
        self._path: List[Point] = []
        self._target: Optional[Point] = None
        self._log("spawn", None)

    @staticmethod
    def _normalise(value: Optional[int]) -> int:
        """Return a grid-cell-center coordinate for ``value``.

        ``None`` maps to the center of the origin cell.
        """
        if value is None:
            return to_cell_center(0)
        return to_cell_center(clamp_coordinate(value))

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Position:
        """Return the current (x, y) position as a Position tuple."""
        return Position((self.x, self.y))

    def distance_to(self, point: Point) -> int:
        """Return the Manhattan distance from the rider to ``point``."""
        return manhattan((self.x, self.y), point)

    def is_idle(self) -> bool:
        """Return True when the rider has no active work."""
        return self.state == STATE_IDLE and not self.orders

    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _now(self) -> int:
        """Return the current simulated tick."""
        return globalvar.get_value("current_tick") or 0

    def _log(self, event: str, order_id: Optional[int]) -> None:
        """Append a status record to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s (order %s) at %s", self.rider_id, event,
                     order_id, (self.x, self.y))

    def _set_target(self, target: Point) -> None:
        """Set a new movement target and plan the path to reach it."""
        target = (clamp_coordinate(target[0]), clamp_coordinate(target[1]))
        self._target = target
        riders = globalvar.get_value("riders") or []
        occupied = {(r.x, r.y) for r in riders if r is not self}
        self._path = self._planner.plan((self.x, self.y), target, occupied)
        # Special case: rider is directly above/below or beside the target.
        self.special_case = self.x == target[0] or self.y == target[1]

    def reset_to_idle(self) -> None:
        """Force the rider into the idle state and clear movement data."""
        self.state = STATE_IDLE
        self.special_case = False
        self._target = None
        self._path = []

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _begin_pickup(self, order) -> None:
        """Transition Idle -> Picking Up for ``order``."""
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._log("accepted_order", order.id)
        self._set_target(order.res_center)

    def _arrive_merchant(self, order) -> None:
        """Transition Picking Up -> Delivering after reaching the restaurant."""
        self.state = STATE_DELIVERING
        order.status = "delivering"
        self._log("arrived_at_merchant", order.id)
        self._set_target(order.cus_center)

    def _deliver(self, order) -> None:
        """Complete the active order and transition to the next state."""
        order.complete(self._now())
        self.orders.pop(0)
        self._log("delivered_to_customer", order.id)
        funds = globalvar.get_value("funds") or 0
        globalvar.set_value("funds", funds + config.get("delivery_fee"))
        if self.orders:
            self._begin_pickup(self.orders[0])
        else:
            self.reset_to_idle()

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _advance(self) -> None:
        """Move along the planned path using up to ``speed`` units.

        Movement is axis-aligned; the rider never leaves the planned path.
        """
        budget = self.speed
        path = self._path
        while budget > 0 and path:
            wx, wy = path[0]
            if (self.x, self.y) == (wx, wy):
                path.pop(0)
                continue
            if self.x != wx:
                step = min(budget, abs(wx - self.x))
                self.x += step if wx > self.x else -step
            else:
                step = min(budget, abs(wy - self.y))
                self.y += step if wy > self.y else -step
            budget -= step
            if (self.x, self.y) == (wx, wy):
                path.pop(0)

    def _arrived(self) -> bool:
        """Return True when the rider stands on its current target."""
        return (
            self._target is not None
            and (self.x, self.y) == self._target
            and not self._path
        )

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the Idle -> Picking Up transition when an order is present,
        moves along the path, and triggers arrival/delivery transitions.
        If no order is assigned but a movement path is pending, the rider
        keeps moving along that path.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning("Rider %s had state %s without orders; resetting",
                               self.rider_id, self.state)
                self.reset_to_idle()
            elif self._path:
                self._advance()
            return

        order = self.orders[0]
        if self.state == STATE_IDLE:
            self._begin_pickup(order)

        self._advance()

        if self._arrived():
            if self.state == STATE_PICKING_UP:
                self._arrive_merchant(order)
            elif self.state == STATE_DELIVERING:
                self._deliver(order)
