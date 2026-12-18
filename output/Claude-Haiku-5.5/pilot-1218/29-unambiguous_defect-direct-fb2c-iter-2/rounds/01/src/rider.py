"""Rider model: state machine, movement and order bookkeeping.

Rider states:
    0 (IDLE)        - available; accepts the next queued order.
    1 (PICKING_UP)  - travelling to the restaurant of the current order.
    2 (DELIVERING)  - travelling to the customer of the current order.

Each call to :meth:`Rider.move` advances the rider by one tick.
"""

import random
from typing import Any, Dict, List, Tuple

from globalvar import get_value
from path_planner import (
    CELL_SIZE,
    GRID_SIZE,
    PathPlanner,
    Point,
    is_intersection,
    is_on_road,
)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES: Dict[int, str] = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

MIN_SPEED = 5
MAX_SPEED = 10
MAX_WAIT_TICKS = 3
MAX_CHAIN_STEPS = 4
MAX_LOG_ENTRIES = 5000

# Spawn slots: midpoints of interior street segments (x on a vertical
# street, y halfway between two intersections). Every slot is on a road
# and none is an integer-hundred point.
_SPAWN_COLUMNS = list(range(1, GRID_SIZE))          # x = 100 .. 700
_SPAWN_ROWS = list(range(GRID_SIZE))                # y = 50 .. 750
_SPAWN_SLOTS = len(_SPAWN_COLUMNS) * len(_SPAWN_ROWS)


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique positive integer identifier.
        x: Current x coordinate (0-800).
        y: Current y coordinate (0-800).
        speed: Distance covered per tick (units/tick).
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: Assigned orders; index 0 is the order being served.
        special_case: True while the rider stands off-street (restaurant or
            customer cell center).
        route: Remaining waypoints for the current movement leg.
        log: Status change records (dicts with "event", "order_id", ...).
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a street segment.

        Args:
            rider_id: Unique positive integer identifier.

        Raises:
            ValueError: If ``rider_id`` is not a positive integer.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise ValueError(f"rider_id must be an integer, got {rider_id!r}")
        if rider_id <= 0:
            raise ValueError(f"rider_id must be positive, got {rider_id}")
        self.rider_id: int = rider_id
        self.x, self.y = self._spawn_point(rider_id)
        self.speed: int = random.randint(MIN_SPEED, MAX_SPEED)
        self.state: int = IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.route: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self.wait_ticks: int = 0
        self._planner = PathPlanner()
        self._record(EVENT_SPAWN, None)

    # ------------------------------------------------------------------
    # Basic accessors
    # ------------------------------------------------------------------
    @staticmethod
    def _spawn_point(rider_id: int) -> Point:
        """Return a deterministic, spread-out street point for a new rider."""
        index = ((rider_id - 1) * 5) % _SPAWN_SLOTS
        col = _SPAWN_COLUMNS[index % len(_SPAWN_COLUMNS)]
        row = _SPAWN_ROWS[index // len(_SPAWN_COLUMNS)]
        return (col * CELL_SIZE, row * CELL_SIZE + CELL_SIZE // 2)

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    # ------------------------------------------------------------------
    # Logging and serialisation
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Any) -> None:
        """Append a status change record to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": int(get_value("tick", 0) or 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider (without log)."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
        }

    # ------------------------------------------------------------------
    # Planning helpers
    # ------------------------------------------------------------------
    def planned_points(self) -> List[Point]:
        """Return the full planned path, starting at the current position.

        The path covers the remaining stages of all assigned orders in
        queue order: restaurant then customer for each order (the first
        order skips the restaurant stage when already delivering).

        Returns:
            List of points beginning with the current position.
        """
        points: List[Point] = [self.position]
        current = self.position
        targets: List[Point] = []
        for index, order in enumerate(self.orders):
            if index == 0 and self.state == DELIVERING:
                targets.append(order.cus_point)
            else:
                targets.append(order.res_point)
                targets.append(order.cus_point)
        for target in targets:
            points.extend(self._planner.plan(current, target))
            current = target
        return points

    def _become_idle(self) -> None:
        """Set the rider to idle and clear any movement leg."""
        self.state = IDLE
        self.route = []
        self.wait_ticks = 0

    def recover(self) -> None:
        """Reset movement state after an unexpected error (error recovery)."""
        self._become_idle()
        self.special_case = not is_on_road(self.position)

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _accept_order(self, order: Any, tick: int) -> None:
        """Idle → Picking Up: start travelling to the restaurant."""
        self.state = PICKING_UP
        self.route = self._planner.plan(self.position, order.res_point)
        self.wait_ticks = 0
        order.status = "picking_up"
        self._record(EVENT_ACCEPTED, order.id)

    def _handle_arrival(self, tick: int) -> None:
        """Process arrival at the current target (restaurant or customer)."""
        order = self.orders[0]
        if self.state == PICKING_UP:
            # Picking Up → Delivering: arrived at the restaurant.
            self.state = DELIVERING
            self.wait_ticks = 0
            order.status = "delivering"
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
            self.route = self._planner.plan(self.position, order.cus_point)
        elif self.state == DELIVERING:
            # Delivering → Idle: order delivered; release the resource.
            self._record(EVENT_DELIVERED, order.id)
            order.complete(int(get_value("tick", 0) or 0))
            self.orders.pop(0)
            self._become_idle()
        else:
            self._become_idle()

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _should_wait(self) -> bool:
        """Return True if the rider should yield to a rider on the next node.

        Conflicts are only checked on intersections. After
        ``MAX_WAIT_TICKS`` consecutive waits the rider proceeds anyway to
        break potential head-on deadlocks.
        """
        if not self.route:
            return False
        next_point = self.route[0]
        if next_point == self.position or not is_intersection(next_point):
            return False
        if self.wait_ticks >= MAX_WAIT_TICKS:
            return False
        for other in get_value("riders", []) or []:
            if other is not self and other.position == next_point:
                return True
        return False

    def _travel(self) -> None:
        """Move up to ``speed`` units along the current route."""
        if self._should_wait():
            self.wait_ticks += 1
            return
        self.wait_ticks = 0
        new_position, self.route = self._planner.step_along(
            self.position, self.route, self.speed
        )
        self.x, self.y = new_position

    def move(self) -> None:
        """Advance the rider by one tick.

        Steps performed in order:
            1. Accept the head order if idle.
            2. Travel along the current route.
            3. Process any arrivals reached this tick (chained, bounded).
            4. Update the ``special_case`` flag.
        """
        tick = int(get_value("tick", 0) or 0)
        if not self.orders:
            self._become_idle()
            self.special_case = not is_on_road(self.position)
            return

        if self.state == IDLE:
            self._accept_order(self.orders[0], tick)
        if self.route:
            self._travel()

        for _ in range(MAX_CHAIN_STEPS):
            if not self.orders:
                self._become_idle()
                break
            if self.route:
                break
            if self.state == IDLE:
                self._accept_order(self.orders[0], tick)
            else:
                self._handle_arrival(tick)

        self.special_case = not is_on_road(self.position)
