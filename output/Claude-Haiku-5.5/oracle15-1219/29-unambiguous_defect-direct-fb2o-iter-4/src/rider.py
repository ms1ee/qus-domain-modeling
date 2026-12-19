"""Rider model: state machine, street movement and event logging."""

import logging
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Set, Tuple

import globalvar
from path_planner import CELL_SIZE, MAP_SIZE, NODE_COORDS, PathPlanner, Point

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Order statuses meaning "appended to a rider but not yet started".
PENDING_STATUSES = ("created", "assigned")

MAX_WAIT_TICKS = 2       # ticks a rider waits for a blocked cell before pushing on
MAX_SETTLE_STEPS = 100   # guard against runaway state transitions
BASE_SPEED = 10          # units per tick for the slowest rider
SPEED_STEP = 5
SPEED_LEVELS = 3


def _interior_midblock_points() -> List[Point]:
    """Return interior road points suitable as rider starting locations.

    Only streets strictly inside the map border are used (lines 100..700),
    and only points that are not restaurant/customer locations (integer
    hundreds) are chosen, so every point lies on a street between two
    intersections.
    """
    inner_lines = [c for c in NODE_COORDS if 0 < c < MAP_SIZE]
    inner_range = [c for c in range(1, MAP_SIZE) if c % CELL_SIZE]
    points: List[Point] = []
    for y in inner_lines:
        for x in inner_range:
            if x % CELL_SIZE:
                points.append((x, y))
    for x in inner_lines:
        for y in inner_range:
            if y % CELL_SIZE:
                points.append((x, y))
    return points


_MIDBLOCK_POINTS = _interior_midblock_points()


def _register(rider: "Rider") -> None:
    """Add ``rider`` to the global rider list, replacing any with the same id."""
    riders = globalvar.get_value("riders")
    if riders is None:
        riders = []
        globalvar.set_value("riders", riders)
    riders[:] = [r for r in riders if r.rider_id != rider.rider_id]
    riders.append(rider)


def _spawn_point(rider_id: int) -> Point:
    """Return a deterministic interior mid-block road point for a rider id."""
    index = ((rider_id - 1) * 97) % len(_MIDBLOCK_POINTS)
    return _MIDBLOCK_POINTS[index]


class Rider:
    """A delivery rider that moves on streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current integer position on the street network.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Orders appended to this rider (not yet delivered).
        special_case: True while the rider is held back by another rider
            (conflict avoidance) or otherwise in a special situation.
        current_order: The order currently being served, if any.
        path: Remaining unit-step route as a deque of points.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on an interior street point and register it.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id = rider_id
        self.planner = PathPlanner()
        self.x, self.y = _spawn_point(rider_id)
        self.speed = BASE_SPEED + SPEED_STEP * ((rider_id - 1) % SPEED_LEVELS)
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.current_order: Optional[Any] = None
        self.path: Deque[Point] = deque()
        self.wait_ticks = 0
        self.log: List[Dict[str, Any]] = []
        _register(self)
        self._record("spawn", None)

    # ------------------------------------------------------------------ helpers
    @property
    def location(self) -> Point:
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @property
    def position(self) -> Point:
        """Alias of ``location``."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human readable state label."""
        return STATE_NAMES.get(self.state, "unknown")

    def _now(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "rider_id": self.rider_id,
                "tick": self._now(),
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )
        logger.info("Rider %s %s order=%s at (%s,%s)",
                    self.rider_id, event, order_id, self.x, self.y)

    # ----------------------------------------------------------- state machine
    def _start_next_order(self) -> bool:
        """Accept the next pending order and begin the pickup trip.

        Returns:
            True if a pickup was started, False if no order is pending.
        """
        pending = next((o for o in self.orders if o.status in PENDING_STATUSES), None)
        if pending is None:
            return False
        self.current_order = pending
        self.state = PICKING_UP
        pending.status = "picking_up"
        self.path = deque(self.planner.plan(self.location, pending.res_pos))
        self._record("accepted_order", pending.id)
        return True

    def _arrive_merchant(self) -> None:
        """Handle arrival at the restaurant and start the delivery trip."""
        order = self.current_order
        self.state = DELIVERING
        order.status = "delivering"
        self.path = deque(self.planner.plan(self.location, order.cus_pos))
        self._record("arrived_at_merchant", order.id)

    def _deliver(self) -> None:
        """Complete the current order and release the rider."""
        order = self.current_order
        order.complete(self._now())
        if order in self.orders:
            self.orders.remove(order)
        self.state = IDLE
        self.current_order = None
        self.path = deque()
        self._record("delivered_to_customer", order.id)

    def _settle(self) -> None:
        """Process zero-distance transitions until the rider is moving or idle."""
        for _ in range(MAX_SETTLE_STEPS):
            if self.state == IDLE:
                if not self._start_next_order():
                    return
            if self.path:
                return
            if self.state == PICKING_UP:
                self._arrive_merchant()
            elif self.state == DELIVERING:
                self._deliver()
            else:
                return
        logger.error("Rider %s exceeded settle limit; recovering", self.rider_id)
        self.recover()

    def _walk(self, occupied: Optional[Set[Point]]) -> None:
        """Advance along the path by up to ``speed`` units this tick.

        Args:
            occupied: Positions of other riders for conflict avoidance, or
                None when no conflict checking applies (direct movement).
                A blocked rider waits up to MAX_WAIT_TICKS ticks (flagging
                special_case) and then pushes through to break deadlocks.
        """
        budget = self.speed
        while budget > 0 and self.path:
            nxt = self.path[0]
            if occupied and nxt in occupied:
                self.special_case = True
                if self.wait_ticks < MAX_WAIT_TICKS:
                    self.wait_ticks += 1
                    return
            self.wait_ticks = 0
            self.special_case = False
            self.path.popleft()
            self.x, self.y = nxt
            budget -= 1

    # ---------------------------------------------------------------- public
    def move(self, occupied: Optional[Set[Point]] = None) -> None:
        """Advance the rider by one tick.

        Starts pickups for newly assigned orders, moves along the street
        route, and performs arrival/delivery state transitions.

        Args:
            occupied: Optional set of cells held by other riders, supplied by
                the system during a simulation tick for conflict avoidance.
        """
        self._settle()
        self._walk(occupied)
        self._settle()

    def recover(self) -> None:
        """Reset transient movement data after an unexpected error."""
        self.path = deque()
        self.wait_ticks = 0
        self.special_case = False
        if self.current_order is None or self.current_order not in self.orders:
            self.state = IDLE
            self.current_order = None

    def planned_route(self) -> List[Point]:
        """Return the full remaining route including pending orders.

        Returns:
            Ordered list of unit points from the rider's current position
            through every restaurant and customer still to be visited.
        """
        points: List[Point] = list(self.path)
        cursor = points[-1] if points else self.location
        targets: List[Point] = []
        if self.state == PICKING_UP and self.current_order is not None:
            targets.append(self.current_order.cus_pos)
        for order in self.orders:
            if order.status in PENDING_STATUSES:
                targets.append(order.res_pos)
                targets.append(order.cus_pos)
        for target in targets:
            points.extend(self.planner.plan(cursor, target))
            cursor = target
        return points

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serializable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "log": self.log,
        }
