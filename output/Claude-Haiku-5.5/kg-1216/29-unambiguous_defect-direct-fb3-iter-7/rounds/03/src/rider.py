"""Rider model: state machine, movement and event logging.

A rider is always in one of three states:

* ``IDLE`` (0): no active order.
* ``PICKING_UP`` (1): travelling to the restaurant of the first order.
* ``DELIVERING`` (2): travelling to the customer of the first order.

Riders start on a mid-block road point (exactly one coordinate is a multiple
of 100) and at a fixed default speed, so initial attributes are reproducible.
The starting road point is derived from the rider ID so that distinct riders
start at distinct positions.  Movement is continuous in integer units: each
tick a rider covers ``speed`` units along the street lattice path toward its
target.  Orders are assigned by appending them to ``rider.orders``.  Every
state transition is recorded in ``rider.log``.
"""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from path_planner import MAP_SIZE, STEP, PathPlanner, Point

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

DEFAULT_SPEED = 10               # units per tick
MAX_WAIT_TICKS = 2               # ticks a rider yields before sharing a node
MAX_LOG_ENTRIES = 1000           # bounded history to keep memory stable


def _is_mid_block_road(point: Point) -> bool:
    """Return True if exactly one coordinate is a multiple of 100.

    Such points lie on a street between two intersections; intersections
    (both multiples of 100) and cell centres (neither multiple of 100) are
    excluded.
    """
    x, y = point
    return (x % 100 == 0) != (y % 100 == 0)


_SPAWN_POINTS: List[Point] = [
    (x, y)
    for x in range(0, MAP_SIZE + 1, STEP)
    for y in range(0, MAP_SIZE + 1, STEP)
    if 0 < x < MAP_SIZE and 0 < y < MAP_SIZE and _is_mid_block_road((x, y))
]


def _current_time() -> int:
    """Return the simulated time stored in the global variable store."""
    return int(globalvar.get_value("time") or 0)


def _all_riders() -> List["Rider"]:
    """Return the shared rider list (creating it if necessary)."""
    riders = globalvar.get_value("riders")
    if riders is None:
        riders = []
        globalvar.set_value("riders", riders)
    return riders


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in units (integers, 0-800).
        speed: Distance covered per tick in units.
        state: One of ``IDLE``, ``PICKING_UP`` or ``DELIVERING``.
        orders: Assigned orders; the first element is the active order.
        special_case: Flag set when the rider is directly above or below its
            current target, or when the target is currently unreachable.
        log: Chronological list of event dictionaries with keys ``event``,
            ``order_id``, ``time``, ``x``, ``y``, ``state`` and ``rider_id``.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a road point derived from its ID.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self._planner = PathPlanner()
        self.x, self.y = self._spawn_point_for(self.rider_id)
        self.speed = DEFAULT_SPEED
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._path: List[Point] = []
        self._target: Optional[Point] = None
        self._wait_ticks = 0
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Point:
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @staticmethod
    def _spawn_point_for(rider_id: int) -> Point:
        """Return a deterministic mid-block road point for ``rider_id``.

        Distinct IDs map to distinct points until the list of road points is
        exhausted, after which the points wrap around.
        """
        return _SPAWN_POINTS[(rider_id - 1) % len(_SPAWN_POINTS)]

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": _current_time(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "rider_id": self.rider_id,
        })
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[:len(self.log) - MAX_LOG_ENTRIES]

    def _is_occupied(self, point: Point) -> bool:
        """Return True if another rider currently stands on ``point``."""
        return any(r is not self and r.position == point
                   for r in _all_riders())

    def _on_lattice(self) -> bool:
        """Return True if the rider stands exactly on a lattice node."""
        return self.x % STEP == 0 and self.y % STEP == 0

    def _activate_order(self, order: Any) -> None:
        """Switch to the picking-up phase for the given active order."""
        self.state = PICKING_UP
        self._path = []
        self._target = None
        order.mark_picking_up()
        self._record("accepted_order", order.id)

    def reset_to_idle(self) -> None:
        """Clear the active route and set the rider to idle."""
        self.state = IDLE
        self._path = []
        self._target = None
        self._wait_ticks = 0
        self.special_case = False

    def _replan(self, target: Point) -> None:
        """Compute the remaining lattice path from the current position.

        If the rider is between two lattice nodes it first finishes the
        segment toward the next node, then continues along the new path.
        """
        if self._on_lattice() or not self._path:
            start = self.position
            if not self._on_lattice():
                start = (STEP * round(self.x / STEP), STEP * round(self.y / STEP))
            path = self._planner.find_path(start, target)
            nodes = path[1:] if (path and self._on_lattice()) else path
        else:
            first = self._path[0]
            nodes = self._planner.find_path(first, target)

        self._target = target
        if not nodes and self.position != target:
            logger.warning("Rider %d cannot reach %s", self.rider_id, target)
            self._path = []
            self.special_case = True
            return
        self._path = nodes
        self.special_case = (self.x == target[0] and self.y != target[1])

    def _advance_towards(self, target: Point) -> None:
        """Move the rider up to ``speed`` units toward ``target`` for one tick.

        Movement follows the street lattice path.  Every segment is
        axis-aligned, so the rider moves exact integer distances.  If the
        next node is occupied the rider yields for up to ``MAX_WAIT_TICKS``
        ticks before sharing the node, which prevents deadlocks.
        """
        if self.position == target:
            self._path = []
            self._target = target
            return

        if self._target != target or (not self._path and self.position != target):
            self._replan(target)
            if not self._path:
                return

        budget = self.speed
        while budget > 0 and self._path:
            nxt = self._path[0]
            dx = nxt[0] - self.x
            dy = nxt[1] - self.y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                self._path.pop(0)
                continue
            if budget >= dist:
                if self._is_occupied(nxt) and self._wait_ticks < MAX_WAIT_TICKS:
                    self._wait_ticks += 1
                    return
                self._wait_ticks = 0
                self.x, self.y = nxt
                budget -= dist
                self._path.pop(0)
            else:
                if dx != 0:
                    self.x += budget if dx > 0 else -budget
                else:
                    self.y += budget if dy > 0 else -budget
                budget = 0

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one simulation tick.

        Handles the state transitions:

        * Idle -> Picking up when an order is assigned (``accepted_order``).
        * Picking up -> Delivering on reaching the restaurant
          (``arrived_at_merchant``).
        * Delivering -> Idle (or the next order) on reaching the customer
          (``delivered_to_customer``).
        """
        if self.state == IDLE:
            if not self.orders:
                return
            self._activate_order(self.orders[0])

        if not self.orders:
            self.reset_to_idle()
            return

        order = self.orders[0]
        target = order.res_pos if self.state == PICKING_UP else order.cus_pos
        self._advance_towards(target)
        if self.position != target:
            return

        now = _current_time()
        if self.state == PICKING_UP:
            self.state = DELIVERING
            self._path = []
            self._target = None
            order.mark_picked_up(now)
            self._record("arrived_at_merchant", order.id)
        else:
            order.complete(now)
            self.orders.pop(0)
            self._path = []
            self._target = None
            self._record("delivered_to_customer", order.id)
            if self.orders:
                self._activate_order(self.orders[0])
            else:
                self.reset_to_idle()

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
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
