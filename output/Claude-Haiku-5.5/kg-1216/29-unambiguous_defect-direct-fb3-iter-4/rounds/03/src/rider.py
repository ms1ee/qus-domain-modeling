"""Rider model: state machine, movement and event logging.

State machine
-------------
* 0 (idle) -> 1 (picking up): an order is waiting in ``orders``; on the next
  ``move()`` the rider starts driving to the restaurant ("accepted_order").
* 1 (picking up) -> 2 (delivering): the rider reaches the restaurant
  ("arrived_at_merchant").
* 2 (delivering) -> 0 (idle): the rider reaches the customer
  ("delivered_to_customer"). If more orders are queued, the rider starts the
  next pickup immediately instead of becoming idle.

Spawn location
--------------
Per the PRD, points whose coordinates are both integer hundreds (e.g. 100,
200) are restaurant/customer locations, while the other grid points are
roads. Riders are spawned on interior street points (not on the outer map
boundary and not at intersections) of the 50-unit lattice, so that the spawn
position is a suitable starting location on a road.
"""

import logging
import random
from collections import deque
from typing import Any, Deque, Dict, List, Optional, Tuple

import config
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

Point = Tuple[int, int]


def _current_tick() -> int:
    """Return the current simulated time from the global store."""
    return int(globalvar.get_value("tick") or 0)


def _spawn_points() -> List[Point]:
    """Return interior street points on the 50-unit lattice.

    A point qualifies when exactly one coordinate is a multiple of the cell
    size (it lies on a street), both coordinates are multiples of 50, and the
    point is strictly inside the map boundary.
    """
    cell = config.CELL_SIZE
    step = cell // 2
    points: List[Point] = []
    for x in range(step, config.MAP_SIZE, step):
        for y in range(step, config.MAP_SIZE, step):
            on_v = x % cell == 0
            on_h = y % cell == 0
            if on_v != on_h:
                points.append((x, y))
    return points


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Distance covered per tick (units/tick).
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while approaching a location directly above,
            below, left or right of the rider.
        log: Event dictionaries with keys "event", "order_id", "tick",
            "rider_id", "x", "y" and "state".
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on an interior street point in idle state.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = random.choice(_spawn_points())
        self.speed = int(config.DEFAULT_RIDER_SPEED)
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._path: Deque[Point] = deque()
        self._target: Optional[Point] = None
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def current_order(self) -> Optional[Any]:
        """The order currently being served, or None."""
        return self.orders[0] if self.orders else None

    @property
    def state_name(self) -> str:
        """Human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self) -> None:
        """Advance the rider by one tick.

        Starts a pickup if the rider is idle with queued orders, then moves
        up to ``speed`` units along the planned route and processes any
        arrival at a restaurant or customer.
        """
        tick = _current_tick()
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._start_pickup()
        self._travel(tick)

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event entry to the rider log."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "rider_id": self.rider_id,
                "tick": _current_tick(),
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def _plan(self, goal: Point) -> None:
        """Compute a street route from the current position to ``goal``.

        Args:
            goal: Restaurant or customer cell center.
        """
        self._target = goal
        self._path = deque(PathPlanner.find_path((self.x, self.y), goal))
        gx, gy = goal
        self.special_case = PathPlanner.is_cell_center(goal) and (
            self.x == gx or self.y == gy
        )

    def _start_pickup(self) -> None:
        """Begin driving to the restaurant of the active order."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._plan(order.res_pos)
        self._record("accepted_order", order.id)

    def _travel(self, tick: int) -> None:
        """Consume up to ``speed`` route points and handle arrival."""
        if self.state == STATE_IDLE or self._target is None:
            return
        budget = self.speed
        while budget > 0 and self._path:
            self.x, self.y = self._path.popleft()
            budget -= 1
        if not self._path:
            self._arrive(tick)

    def _arrive(self, tick: int) -> None:
        """Process arrivals at the current route target.

        Loops so that zero-length legs (e.g. restaurant and customer in the
        same cell) are resolved within the same tick.

        Args:
            tick: Current simulated time.
        """
        while self.state != STATE_IDLE and self._target is not None and not self._path:
            order = self.orders[0]
            if self.state == STATE_PICKING_UP:
                order.pickup_tick = tick
                order.status = "delivering"
                self.state = STATE_DELIVERING
                self._record("arrived_at_merchant", order.id)
                self._plan(order.cus_pos)
            else:
                self._complete(order, tick)
                self.orders.pop(0)
                self._target = None
                self._path.clear()
                if self.orders:
                    self._start_pickup()
                else:
                    self.state = STATE_IDLE
                    self.special_case = False

    def _complete(self, order: Any, tick: int) -> None:
        """Finish an order: update records, pay the fee and log the event.

        Args:
            order: The order that has been delivered.
            tick: Current simulated time.
        """
        order.complete_tick = tick
        order.status = "completed"
        funds = globalvar.get_value("funds") or 0
        globalvar.set_value("funds", funds + config.DELIVERY_FEE)
        history = globalvar.get_value("order_history")
        if history is not None:
            history.append(order.to_dict())
        self._record("delivered_to_customer", order.id)
        logger.info(
            "Rider %d delivered order %d at tick %d", self.rider_id, order.id, tick
        )
