"""Rider model: state machine, movement along planned routes and event log.

Rider states:
    0 IDLE        -- available; no assigned order in progress
    1 PICKING_UP  -- en route to the restaurant
    2 DELIVERING  -- en route to the customer

Transitions happen inside ``Rider.move()``:
    IDLE -> PICKING_UP when an order is present in ``orders`` (log
            ``accepted_order``)
    PICKING_UP -> DELIVERING on arrival at the restaurant (log
            ``arrived_at_merchant``)
    DELIVERING -> IDLE on arrival at the customer (log
            ``delivered_to_customer``)

New riders spawn idle at the centre of the first grid cell (50, 50) with a
default speed of 1 unit per tick.
"""

from __future__ import annotations

import logging
from typing import Any

import globalvar
from order_model import Order
from path_planner import PathPlanner, is_street_point

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

DEFAULT_SPEED = 1
DEFAULT_SPAWN_X = 50
DEFAULT_SPAWN_Y = 50
MAX_LOG_ENTRIES = 2000
MAX_TRAIL_POINTS = 2000

_planner = PathPlanner()


class Rider:
    """A delivery rider that moves across the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units (0-800).
        speed: Distance covered per tick (units/tick).
        state: Current status enum (0, 1 or 2).
        orders: Assigned orders; ``orders[0]`` is the one in progress.
        special_case: True while routing to or from an off-street location.
        log: Chronological event entries (dicts with ``event`` and ``order_id``).
        path: Current waypoint list.
        next_index: Index of the next waypoint to reach.
        trail: Positions visited while serving the current order.
    """

    def __init__(
        self,
        rider_id: int,
        speed: int = DEFAULT_SPEED,
        x: int = DEFAULT_SPAWN_X,
        y: int = DEFAULT_SPAWN_Y,
    ) -> None:
        """Create a rider. New riders spawn idle at the (50, 50) cell centre.

        Args:
            rider_id: Unique rider identifier.
            speed: Movement speed in units per tick (must be positive).
            x: Initial x coordinate.
            y: Initial y coordinate.

        Raises:
            ValueError: If speed is not positive.
        """
        if int(speed) <= 0:
            raise ValueError("rider speed must be positive")
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = IDLE
        self.orders: list[Order] = []
        self.special_case = False
        self.log: list[dict[str, Any]] = []
        self.path: list[tuple[int, int]] = []
        self.next_index = 0
        self.trail: list[tuple[int, int]] = [(self.x, self.y)]
        self._record("spawn", None)
        logger.info("Rider %s spawned at (%s, %s)", self.rider_id, self.x, self.y)

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------
    def position(self) -> tuple[int, int]:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self) -> Order | None:
        """Return the order currently being served, if any."""
        return self.orders[0] if self.orders else None

    def reset_to_idle(self) -> None:
        """Force the rider into the idle state and clear its route."""
        self.state = IDLE
        self.path = []
        self.next_index = 0
        self.special_case = False

    def resume_path(self) -> None:
        """Rebuild the route after the rider was restored from saved state."""
        if not self.orders:
            self.reset_to_idle()
            return
        if self.state == PICKING_UP:
            self._set_path(self.orders[0].res_pos)
        elif self.state == DELIVERING:
            self._set_path(self.orders[0].cus_pos)
        else:
            self.reset_to_idle()

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles state transitions, movement along the route and the
        corresponding event log entries.
        """
        if self.state == IDLE:
            if not self.orders:
                return
            self._accept_next_order()
        if self.state in (PICKING_UP, DELIVERING):
            self._travel()
            if self._path_done():
                self._handle_arrival()

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _now(self) -> int:
        """Return the current simulated tick from the global store."""
        tick = globalvar.get_value("tick")
        return int(tick) if isinstance(tick, int) else 0

    def _record(self, event: str, order_id: int | None) -> None:
        """Append an event to the rider log, trimming old entries."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": self._now(),
                "x": self.x,
                "y": self.y,
                "state": self.state,
                "speed": self.speed,
            }
        )
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]

    def _set_path(self, target: tuple[int, int]) -> None:
        """Plan a route from the current position to ``target``."""
        start = (self.x, self.y)
        self.path = _planner.plan(start, target)
        self.next_index = 1
        self.special_case = PathPlanner.is_special_case(start, target)

    def _path_done(self) -> bool:
        """Return True when every waypoint of the route has been reached."""
        return self.next_index >= len(self.path)

    def _append_trail(self) -> None:
        """Record the current position in the trail if it changed."""
        point = (self.x, self.y)
        if not self.trail or self.trail[-1] != point:
            self.trail.append(point)
            if len(self.trail) > MAX_TRAIL_POINTS:
                del self.trail[: len(self.trail) - MAX_TRAIL_POINTS]

    def _accept_next_order(self) -> None:
        """Transition IDLE -> PICKING_UP for the first queued order."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.mark_picking_up()
        self.trail = [(self.x, self.y)]
        self._set_path(order.res_pos)
        self._record("accepted_order", order.id)
        logger.info("Rider %s accepted order %s", self.rider_id, order.id)

    def _handle_arrival(self) -> None:
        """Process arrival at the current waypoint target."""
        order = self.orders[0]
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.mark_delivering(self._now())
            self._record("arrived_at_merchant", order.id)
            self._set_path(order.cus_pos)
            logger.info("Rider %s picked up order %s", self.rider_id, order.id)
        elif self.state == DELIVERING:
            self._record("delivered_to_customer", order.id)
            order.complete(self._now())
            self.orders.pop(0)
            self.reset_to_idle()
            logger.info("Rider %s delivered order %s", self.rider_id, order.id)

    def _travel(self) -> None:
        """Move up to ``speed`` units along the remaining route.

        Each waypoint is reached exactly; if the budget runs out mid-segment
        the rider stops partway along the axis-aligned segment.
        """
        budget = self.speed
        while budget > 0 and not self._path_done():
            tx, ty = self.path[self.next_index]
            dx, dy = tx - self.x, ty - self.y
            distance = abs(dx) + abs(dy)
            if distance <= budget:
                self.x, self.y = tx, ty
                budget -= distance
                self.next_index += 1
                self._append_trail()
            else:
                if dx != 0:
                    step = min(abs(dx), budget)
                    self.x += step if dx > 0 else -step
                    budget -= step
                if budget > 0 and dy != 0:
                    step = min(abs(dy), budget)
                    self.y += step if dy > 0 else -step
                    budget -= step
                self._append_trail()
                break

    def __repr__(self) -> str:
        """Return a concise debugging representation."""
        return (
            f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
            f"state={self.state_name}, orders={[o.id for o in self.orders]})"
        )


__all__ = [
    "Rider",
    "IDLE",
    "PICKING_UP",
    "DELIVERING",
    "STATE_NAMES",
    "DEFAULT_SPEED",
    "is_street_point",
]
