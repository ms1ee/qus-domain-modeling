"""Rider model: state machine, movement and event logging.

A rider is always in one of three states:

* ``IDLE`` (0): no active order.
* ``PICKING_UP`` (1): travelling to the restaurant of the first order.
* ``DELIVERING`` (2): travelling to the customer of the first order.

Orders are assigned by appending them to ``rider.orders``.  The state machine
reacts on each call to :meth:`Rider.move`, which advances the rider by one
tick.  Every transition is recorded in ``rider.log``.
"""

import logging
import random
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import MAP_SIZE, STEP, PathPlanner, Point, is_street

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

SPEED_CHOICES = (50, 100, 150)   # units per tick
MAX_WAIT_TICKS = 2               # ticks a rider yields before sharing a node
MAX_LOG_ENTRIES = 1000           # bounded history to keep memory stable

_ROAD_POINTS: List[Point] = [
    (x, y)
    for x in range(0, MAP_SIZE + 1, STEP)
    for y in range(0, MAP_SIZE + 1, STEP)
    if is_street((x, y))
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
        x, y: Current position in units.
        speed: Distance covered per tick in units.
        state: One of ``IDLE``, ``PICKING_UP`` or ``DELIVERING``.
        orders: Assigned orders; the first element is the active order.
        special_case: Flag set when the rider is directly above or below its
            current target, or when the target is currently unreachable.
        log: Chronological list of event dictionaries with keys ``event``,
            ``order_id``, ``time``, ``x``, ``y``, ``state`` and ``rider_id``.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a free road point with a random speed.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self._planner = PathPlanner()
        self.x, self.y = self._random_road_point()
        self.speed = random.choice(SPEED_CHOICES)
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._path: List[Point] = []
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
    def _random_road_point() -> Point:
        """Pick a road point, preferring one that no other rider occupies."""
        occupied = {r.position for r in _all_riders()}
        free = [p for p in _ROAD_POINTS if p not in occupied]
        return random.choice(free or _ROAD_POINTS)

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

    def _activate_order(self, order: Any) -> None:
        """Switch to the picking-up phase for the given active order."""
        self.state = PICKING_UP
        self._path = []
        order.mark_picking_up()
        self._record("accepted_order", order.id)

    def reset_to_idle(self) -> None:
        """Clear the active route and set the rider to idle."""
        self.state = IDLE
        self._path = []
        self._wait_ticks = 0
        self.special_case = False

    def _advance_towards(self, target: Point) -> None:
        """Move along the planned path toward ``target`` for one tick.

        The rider covers at most ``speed`` units, moving one lattice step
        (50 units) at a time.  If the next node is occupied it waits up to
        ``MAX_WAIT_TICKS`` ticks before sharing the node, which prevents
        head-on deadlocks.
        """
        if (not self._path
                or self._path[0] != self.position
                or self._path[-1] != target):
            path = self._planner.find_path(self.position, target)
            if not path:
                logger.warning("Rider %d cannot reach %s", self.rider_id, target)
                self._path = []
                self.special_case = True
                return
            self._path = path
            self.special_case = (self.x == target[0] and self.y != target[1])

        budget = self.speed
        while budget >= STEP and len(self._path) > 1:
            nxt = self._path[1]
            if self._is_occupied(nxt) and self._wait_ticks < MAX_WAIT_TICKS:
                self._wait_ticks += 1
                return
            self._wait_ticks = 0
            self._path.pop(0)
            self.x, self.y = nxt
            budget -= STEP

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
            order.mark_picked_up(now)
            self._record("arrived_at_merchant", order.id)
        else:
            order.complete(now)
            self.orders.pop(0)
            self._path = []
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
