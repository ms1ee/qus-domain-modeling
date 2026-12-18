"""Rider model: state machine, street-based movement and status logging."""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from path_planner import BLOCK_LENGTH, PathPlanner, Point, manhattan
from order_model import STATUS_DELIVERING, STATUS_PICKING_UP

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

SPEED_CHOICES = (60, 80, 100)
# Spawn points lie on streets mid-block (one coordinate on a grid line, the
# other not on a 100-multiple), so riders start on a road, not on a location.
SPAWN_POINTS: List[Point] = [
    (50, 0), (750, 800), (0, 250), (800, 350), (450, 0),
    (350, 800), (0, 450), (800, 550), (450, 400), (250, 200),
]
MAX_WAIT_TICKS = 2

_planner = PathPlanner()


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current road coordinates.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; the first one is the active order.
        special_case: True while driving straight along a single street
            towards a target that shares its row or column.
        log: Status records (dicts with keys tick, x, y, state, order_id, event).
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a road and log its spawn.

        Args:
            rider_id: Non-negative unique integer identifier.

        Raises:
            ValueError: If ``rider_id`` is not an integer (or is negative).
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) or rider_id < 0:
            raise ValueError(f"rider_id must be a non-negative integer, got {rider_id!r}")
        self.rider_id: int = rider_id
        self.x, self.y = SPAWN_POINTS[rider_id % len(SPAWN_POINTS)]
        self.speed: int = SPEED_CHOICES[rider_id % len(SPEED_CHOICES)]
        self.state: int = IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._path: List[Point] = []
        self._budget: int = 0
        self._wait_ticks: int = 0
        self._finished: List[Any] = []
        self._record("spawn", None)
        logger.debug("Rider %d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    # ------------------------------------------------------------------ helpers
    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _current_tick(self) -> int:
        return int(globalvar.get_value("current_tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status record to the rider's log."""
        self.log.append({
            "tick": self._current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "order_id": order_id,
            "event": event,
        })

    def _start_leg(self, target: Point) -> None:
        """Plan the street route from the current position to ``target``."""
        here = self.position()
        self._path = _planner.plan(here, target)
        self._budget = 0
        self.special_case = here != target and (
            self.x == target[0] or self.y == target[1]
        )

    def _is_blocked(self) -> bool:
        """Return True if moving now would cause a head-on swap with a rider.

        A rider waits when the next point is occupied by a rider that wants
        to move onto our current point. After MAX_WAIT_TICKS the rider
        proceeds anyway, which prevents deadlock.
        """
        if not self._path or self._wait_ticks >= MAX_WAIT_TICKS:
            return False
        here = self.position()
        nxt = self._path[0]
        for other in globalvar.get_value("riders", []) or []:
            if other is self:
                continue
            if other.position() == nxt and other._path and other._path[0] == here:
                return True
        return False

    def _advance(self) -> None:
        """Consume speed budget and move along the planned path.

        Each step costs its street distance (a full block is BLOCK_LENGTH; a
        mid-block start may be shorter). A step is taken only when the
        accumulated budget covers its cost, so the rider never leaves a road.
        """
        self._budget += self.speed
        while self._path:
            nxt = self._path[0]
            cost = manhattan(self.position(), nxt)
            if self._budget < cost:
                break
            self.x, self.y = nxt
            self._path.pop(0)
            self._budget -= cost
        if not self._path:
            self._budget = 0

    def _check_arrival(self, order: Any) -> None:
        """Handle pickup and delivery arrivals and the associated transitions."""
        if self.state == PICKING_UP:
            target = order.restaurant
        elif self.state == DELIVERING:
            target = order.customer
        else:
            return
        if self._path:
            return
        if self.position() != target:
            # Recovery path: no route left but not at the target yet.
            self._start_leg(target)
            return

        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.mark_status(STATUS_DELIVERING)
            self._record("arrived_at_merchant", order.id)
            self._start_leg(order.customer)
        else:
            self._record("delivered_to_customer", order.id)
            order.complete(self._current_tick())
            if order in self.orders:
                self.orders.remove(order)
            self._finished.append(order)
            self.state = IDLE
            self.special_case = False
            self._path = []
            self._budget = 0
            self._wait_ticks = 0

    # --------------------------------------------------------------- public API
    def move(self) -> None:
        """Advance the rider by one tick.

        Performs the state transitions and their log entries:
            idle -> picking up   ("accepted_order") when an order is assigned
            picking up -> delivering ("arrived_at_merchant") at the restaurant
            delivering -> idle   ("delivered_to_customer") at the customer
        """
        if not self.orders:
            if self.state != IDLE:
                self.reset_to_idle()
            return

        order = self.orders[0]
        if self.state == IDLE:
            self.state = PICKING_UP
            order.mark_status(STATUS_PICKING_UP)
            self._record("accepted_order", order.id)
            self._start_leg(order.restaurant)

        if self._path:
            if self._is_blocked():
                self._wait_ticks += 1
            else:
                self._wait_ticks = 0
                self._advance()
        self._check_arrival(order)

    def pop_finished(self) -> List[Any]:
        """Return and clear the orders delivered since the last call."""
        finished = self._finished
        self._finished = []
        return finished

    def reset_to_idle(self) -> None:
        """Clear movement state (used for error recovery)."""
        self.state = IDLE
        self._path = []
        self._budget = 0
        self._wait_ticks = 0
        self.special_case = False

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "order_ids": [o.id for o in self.orders],
            "special_case": self.special_case,
            "log": list(self.log),
        }
