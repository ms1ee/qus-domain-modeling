"""Rider model: state machine, movement and per-rider event log."""

from __future__ import annotations

import logging
from typing import Any

import globalvar
from path_planner import PathPlanner, alignment

LOGGER = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Riders live on grid cell centres; cell (0, 0) has its centre at (50, 50).
SPAWN_POSITION = (50, 50)
DEFAULT_SPEED = 10
_PLANNER = PathPlanner()


def _now() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("tick", 0))


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True while the rider travels straight toward a target
            that is directly above, below, left or right of it, or while it
            is waiting for another rider to clear the way.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the spawn position and log the spawn.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = SPAWN_POSITION
        self.speed = int(globalvar.get_value("rider_speed", DEFAULT_SPEED))
        self.state = IDLE
        self.orders: list[Any] = []
        self.special_case = False
        self.log: list[dict[str, Any]] = []
        self._path: list[tuple[int, int]] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Properties and serialisation
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> tuple[int, int]:
        """Return the current ``(x, y)`` position."""
        return self.x, self.y

    @property
    def state_name(self) -> str:
        """Return a human readable state, noting queued orders when idle."""
        name = STATE_NAMES.get(self.state, "unknown")
        if self.state == IDLE and self.orders:
            name += " (order queued)"
        return name

    def to_dict(self) -> dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
        }

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
            f"state={self.state_name})"
        )

    # ------------------------------------------------------------------ #
    # Logging helpers
    # ------------------------------------------------------------------ #
    def _record(self, event: str, order_id: int | None) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        LOGGER.info("Rider %d: %s (order %s)", self.rider_id, event, order_id)

    # ------------------------------------------------------------------ #
    # State transitions
    # ------------------------------------------------------------------ #
    def _current_target(self) -> tuple[int, int] | None:
        """Return the point the rider is currently heading to."""
        if not self.orders:
            return None
        if self.state == PICKING_UP:
            return self.orders[0].restaurant_center
        if self.state == DELIVERING:
            return self.orders[0].customer_center
        return None

    def _begin_pickup(self) -> None:
        """Transition Idle -> Picking Up for the first queued order."""
        self.state = PICKING_UP
        self._path = []
        order = self.orders[0]
        order.mark_accepted()
        self._record("accepted_order", order.id)

    def _arrive(self) -> None:
        """Handle arrival at the current target (restaurant or customer)."""
        order = self.orders[0]
        if self.state == PICKING_UP:
            self.state = DELIVERING
            self.special_case = False
            order.mark_picked_up(_now())
            self._record("arrived_at_merchant", order.id)
            return

        # DELIVERING: the order is complete.
        self.orders.pop(0)
        earnings = order.complete(_now())
        funds = int(globalvar.get_value("funds", 0))
        globalvar.set_value("funds", funds + earnings)
        self._record("delivered_to_customer", order.id)
        self.special_case = False
        self.state = IDLE
        if self.orders:
            self._begin_pickup()

    # ------------------------------------------------------------------ #
    # Movement
    # ------------------------------------------------------------------ #
    def _blocked_by(self, point: tuple[int, int]) -> bool:
        """Return True if a higher-priority moving rider occupies ``point``.

        Priority is given to lower rider IDs, and idle riders never block.
        Because the lowest-ID active rider never yields, the scheme cannot
        produce a circular wait (deadlock).
        """
        for other in globalvar.get_value("riders", []) or []:
            if other is self:
                continue
            if (
                other.state != IDLE
                and other.rider_id < self.rider_id
                and other.position == point
            ):
                return True
        return False

    def _advance(self) -> None:
        """Consume up to ``speed`` units of movement along the planned path."""
        budget = self.speed
        while budget > 0 and self._path:
            nxt = self._path[0]
            if self.position == nxt:
                self._path.pop(0)
                continue
            if self._blocked_by(nxt):
                self.special_case = True
                LOGGER.debug("Rider %d waiting at %s", self.rider_id, nxt)
                return
            dx = nxt[0] - self.x
            dy = nxt[1] - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = nxt
                budget -= dist
                self._path.pop(0)
            else:
                if dx != 0:
                    self.x += budget if dx > 0 else -budget
                else:
                    self.y += budget if dy > 0 else -budget
                budget = 0

    def move(self) -> None:
        """Advance the rider by one tick.

        Performs the Idle -> Picking Up transition when an order is queued,
        moves along the street grid toward the active target, and triggers the
        arrival transitions (Picking Up -> Delivering, Delivering -> Idle).
        """
        if self.state == IDLE:
            if not self.orders:
                return
            self._begin_pickup()

        if not self.orders:
            self.state = IDLE
            return

        target = self._current_target()
        if target is None:
            return

        here = self.position
        if here != target and not self._path:
            self._path = _PLANNER.plan_route(here, target)[1:]
            self.special_case = alignment(here, target) is not None

        if self._path:
            self._advance()

        if self.position == target and not self._path:
            self._arrive()
