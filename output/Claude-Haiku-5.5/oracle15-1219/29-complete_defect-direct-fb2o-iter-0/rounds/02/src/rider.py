"""Rider model: state machine, grid movement and order execution.

State machine:
    IDLE (0)        -> PICKING_UP (1) when an order is assigned/accepted
    PICKING_UP (1)  -> DELIVERING (2) on arrival at the restaurant
    DELIVERING (2)  -> IDLE (0) on delivery (or PICKING_UP (1) if queued)

Movement: every tick the rider travels exactly ``speed`` units (or less if it
reaches a node) along the planned street path. Path nodes lie on the 50-unit
lattice; between nodes the rider moves axis-aligned.
"""

import logging
from typing import Any, Dict, List, Optional, Set, Tuple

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

DEFAULT_X = 50               # centre of grid cell (0, 0)
DEFAULT_Y = 50
DEFAULT_SPEED = 10           # units per tick
LATTICE = 50                 # path node spacing in units
MAX_WAIT_TICKS = 3           # ticks to wait for a blocked node before forcing

_PLANNER = PathPlanner()


def _current_tick() -> int:
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("tick", 0) or 0)


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class Rider:
    """A delivery rider that moves on the street grid and executes orders."""

    def __init__(
        self,
        rider_id: int,
        x: int = DEFAULT_X,
        y: int = DEFAULT_Y,
        speed: int = DEFAULT_SPEED,
    ) -> None:
        """Create a rider in the idle state and log its spawn.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (0-800), default 50 (cell centre).
            y: Initial y coordinate (0-800), default 50 (cell centre).
            speed: Movement speed in units per tick, default 10.
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.distance = 0
        self.path: List[Tuple[int, int]] = []
        self._path_target: Optional[Tuple[int, int]] = None
        self.wait_ticks = 0
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Public helpers
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_target(self) -> Optional[Tuple[int, int]]:
        """Return the active destination, or None when no order is held."""
        if not self.orders:
            return None
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            return order.res_pos
        return order.cus_pos

    def move(self) -> Optional[Any]:
        """Advance the rider by one tick.

        Handles the idle -> picking up transition, movement along the planned
        path, arrival at the restaurant and delivery to the customer.

        Returns:
            The completed Order when a delivery finishes this tick, else None.
        """
        if self.state == STATE_IDLE:
            if not self.orders:
                return None
            self._accept_head_order()

        if not self.orders:
            # Consistency guard: a non-idle rider without orders becomes idle.
            self.state = STATE_IDLE
            self._reset_navigation()
            return None

        order = self.orders[0]
        target = self.current_target()
        if self.position != target:
            self._advance(target)
        if self.position != target:
            return None

        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self._reset_navigation()
            self._record("arrived_at_merchant", order.id)
            return None

        # Delivering and at the customer's location.
        self.orders.pop(0)
        order.complete(_current_tick())
        self._reset_navigation()
        self._record("delivered_to_customer", order.id)
        self.state = STATE_IDLE
        if self.orders:
            self._accept_head_order()
        return order

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the rider's current snapshot."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "special_case": self.special_case,
            "distance": self.distance,
            "orders": [o.id for o in self.orders],
        }

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
            f"state={self.state_name}, orders={len(self.orders)})"
        )

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
        }
        self.log.append(entry)
        logger.debug("rider %d: %s order=%s", self.rider_id, event, order_id)

    def _accept_head_order(self) -> None:
        """Start working on the order at the head of the queue."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        order.rider_id = self.rider_id
        order.route = [self.position]
        self._reset_navigation()
        self._record("accepted_order", order.id)

    def _reset_navigation(self) -> None:
        """Clear the cached path and waiting information."""
        self.path = []
        self._path_target = None
        self.wait_ticks = 0
        self.special_case = False

    def _riders(self) -> List["Rider"]:
        """Return the list of all riders from the global store."""
        return globalvar.get_value("riders", []) or []

    def _blocked_positions(self) -> Set[Tuple[int, int]]:
        """Positions currently occupied by other riders."""
        return {r.position for r in self._riders() if r is not self}

    def _is_occupied(self, point: Tuple[int, int]) -> bool:
        """Return True if another rider stands on ``point``."""
        return any(r is not self and r.position == point for r in self._riders())

    def _at_node(self) -> bool:
        """Return True if the rider stands exactly on a lattice node."""
        return self.x % LATTICE == 0 and self.y % LATTICE == 0

    def _advance(self, target: Tuple[int, int]) -> None:
        """Travel up to ``speed`` units toward ``target`` along the street path.

        Between nodes the rider moves axis-aligned. Occupancy is only checked
        when the rider stands on a node and is about to enter the next one.
        If the next node is occupied the rider waits and replans with
        occupancy penalties; after ``MAX_WAIT_TICKS`` waits it proceeds to
        break potential deadlocks.
        """
        order = self.orders[0]
        budget = self.speed
        while budget > 0 and self.position != target:
            if not self.path or self._path_target != target:
                self.path = _PLANNER.plan(
                    self.position, target, self._blocked_positions()
                )
                self._path_target = target
                self.special_case = PathPlanner.alignment(self.position, target) is not None
                if not self.path:
                    break
            nxt = self.path[0]
            if self._at_node() and self._is_occupied(nxt):
                if self.wait_ticks < MAX_WAIT_TICKS:
                    self.wait_ticks += 1
                    self.special_case = True
                    self.path = []
                    self._path_target = None
                    break
                logger.info("rider %d breaking deadlock at %s", self.rider_id, nxt)

            dx = nxt[0] - self.x
            dy = nxt[1] - self.y
            dist = abs(dx) + abs(dy)
            step = min(budget, dist)
            self.x += _sign(dx) * step
            self.y += _sign(dy) * step
            budget -= step
            self.distance += step
            order.distance += step
            if self.position == nxt:
                self.path.pop(0)
                self.wait_ticks = 0
                self.special_case = False
                order.route.append(nxt)
