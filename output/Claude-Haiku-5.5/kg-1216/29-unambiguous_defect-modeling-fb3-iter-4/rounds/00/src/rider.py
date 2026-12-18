"""Rider model: position, state machine, route following and event logging.

A rider is idle (0) until an order is appended to ``orders``. On the next
call to :meth:`Rider.move` it switches to picking up (1), drives to the
restaurant, switches to delivering (2), drives to the customer, completes the
order and returns to idle (0) or starts the next queued order.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

from config import CELL_SIZE, GRID_CELLS
from globalvar import get_value
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

BASE_SPEED = 40
SPEED_STEP = 10
SPEED_LEVELS = 4
SPAWN_STRIDE = 7

_planner = PathPlanner()
_SPAWN_NODES: List[Tuple[int, int]] = [
    (gx * CELL_SIZE, gy * CELL_SIZE)
    for gy in range(GRID_CELLS + 1)
    for gx in range(GRID_CELLS + 1)
]


def _current_tick() -> int:
    """Return the simulation tick from the global store (0 if unset)."""
    tick = get_value("current_tick")
    return int(tick) if tick is not None else 0


class Rider:
    """A delivery rider moving along the street network.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current integer coordinates (always on a street).
        speed: Movement speed in map units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while heading straight up or down to a target.
        log: List of status-change records (dicts with at least the keys
            ``event`` and ``order_id``).
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider placed on a street junction.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id = int(rider_id)
        start_x, start_y = _SPAWN_NODES[(self.rider_id * SPAWN_STRIDE) % len(_SPAWN_NODES)]
        self.x = start_x
        self.y = start_y
        self.speed = BASE_SPEED + SPEED_STEP * (self.rider_id % SPEED_LEVELS)
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._path: List[Tuple[int, int]] = []
        self._record("spawn", None)
        logger.info("Rider #%d spawned at (%d, %d) speed %d",
                    self.rider_id, self.x, self.y, self.speed)

    # ------------------------------------------------------------------
    # Public helpers
    # ------------------------------------------------------------------
    def position(self) -> Tuple[int, int]:
        """Return the current ``(x, y)`` coordinates."""
        return (self.x, self.y)

    def next_stop(self) -> Tuple[int, int]:
        """Return the next street junction the rider will reach.

        Riders only stop at junctions, so this is either the next junction
        on the current route or the current position when no route is active.
        """
        if self._path:
            return self._path[0]
        return (self.x, self.y)

    def reset_idle(self) -> None:
        """Force the rider back to the idle state and clear its route."""
        self.state = IDLE
        self._path = []
        self.special_case = False

    def move(self) -> None:
        """Advance this rider by one tick.

        Moves up to ``speed`` units along the street network and performs
        every state transition that happens during the tick, logging each one.
        """
        if not self.orders:
            self.reset_idle()
            return
        if self.state == IDLE:
            self._start_pickup()

        budget = self.speed
        while True:
            if self._path:
                if budget <= 0:
                    break
                budget -= self._advance(budget)
                continue

            order = self.orders[0]
            if self.state == PICKING_UP:
                self._record("arrived_at_merchant", order.id)
                self.state = DELIVERING
                self._set_path(order.customer_pos)
                continue
            if self.state == DELIVERING:
                self._finish_order(order)
                if not self.orders:
                    break
                self._start_pickup()
                continue
            break

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change record to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider #%d %s order=%s at (%d, %d)",
                     self.rider_id, event, order_id, self.x, self.y)

    def _set_path(self, goal: Tuple[int, int]) -> None:
        """Plan a street route from the current junction to ``goal``."""
        self.special_case = goal[0] == self.x and goal[1] != self.y
        self._path = _planner.plan((self.x, self.y), goal)

    def _advance(self, budget: int) -> int:
        """Move toward the next path node by at most ``budget`` units.

        Returns:
            The number of units actually travelled.
        """
        target = self._path[0]
        if (self.x, self.y) == target:
            self._path.pop(0)
            return 0
        dx = target[0] - self.x
        dy = target[1] - self.y
        if dx != 0:
            step = min(budget, abs(dx))
            self.x += step if dx > 0 else -step
        else:
            step = min(budget, abs(dy))
            self.y += step if dy > 0 else -step
        if (self.x, self.y) == target:
            self._path.pop(0)
        return step

    def _start_pickup(self) -> None:
        """Enter the picking-up state for the active order."""
        order = self.orders[0]
        self.state = PICKING_UP
        self._record("accepted_order", order.id)
        self._set_path(order.restaurant_pos)

    def _finish_order(self, order: Any) -> None:
        """Complete the active order and release the rider."""
        order.complete(_current_tick())
        self.orders.pop(0)
        self._record("delivered_to_customer", order.id)
        self.state = IDLE
        self._path = []
        self.special_case = False
