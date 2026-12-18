"""Rider model: state machine, street-based movement, and event logging.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (en route to the restaurant)
    2 - delivering (en route to the customer)
"""

from collections import deque
from typing import Any, Deque, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}
DEFAULT_SPEED = 10
DELIVERY_FEE = 30
SPAWN_COLUMNS = 8
SPAWN_ROWS = 7
SPAWN_CAPACITY = SPAWN_COLUMNS * SPAWN_ROWS


def spawn_point(rider_id: int) -> Tuple[int, int]:
    """Return a unique starting road position for a rider.

    Riders start in the interior of a horizontal street (y is a multiple of
    100, x is mid-block). Such points are on a road and are not restaurant
    or customer locations. The 56 positions are cycled for larger IDs.

    Args:
        rider_id: Rider identifier (any integer).

    Returns:
        Starting ``(x, y)`` position on a road.
    """
    index = rider_id % SPAWN_CAPACITY
    col = index % SPAWN_COLUMNS
    row = index // SPAWN_COLUMNS
    return col * 100 + 50, (row + 1) * 100


def _current_tick() -> int:
    """Return the simulation tick from the global store."""
    return int(globalvar.get_value("current_tick", 0))


class Rider:
    """A delivery rider that moves on streets and serves orders in sequence.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current integer position.
        speed: Distance covered per tick, in units.
        state: One of STATE_IDLE, STATE_PICKING_UP, STATE_DELIVERING.
        orders: Assigned orders; the first element is the active order.
        special_case: True while the rider approaches its target along a
            straight line (directly above, below, left or right of it).
        log: Event dictionaries with keys ``event``, ``order_id``, ``tick``,
            ``x`` and ``y``.
    """

    def __init__(self, rider_id: int, speed: int = DEFAULT_SPEED) -> None:
        """Create a rider at a road position with an idle status.

        Args:
            rider_id: Unique rider identifier (integer).
            speed: Movement speed in units per tick.

        Raises:
            ValueError: If ``rider_id`` is not an integer or ``speed`` is not
                a positive integer.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int):
            raise ValueError("rider_id must be an integer")
        if not isinstance(speed, int) or speed <= 0:
            raise ValueError("speed must be a positive integer")
        self.rider_id = rider_id
        self.x, self.y = spawn_point(rider_id)
        self.speed = speed
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.planner = PathPlanner()
        self.path: Deque[Tuple[int, int]] = deque()
        self.log: List[Dict[str, Any]] = []
        self.total_distance = 0
        self._order_steps = 0
        self._record("spawn", None)

    @property
    def status_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self) -> None:
        """Advance the rider by one simulation tick.

        An idle rider with a queued order accepts it and heads to the
        restaurant. A busy rider moves up to ``speed`` units along its
        planned path and performs state transitions when it arrives.
        """
        tick = _current_tick()
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._accept_order(tick)
        self._advance(tick)

    def recover(self) -> None:
        """Restore a consistent state after an unexpected error.

        Clears the path and re-plans toward the current target. Riders with
        no orders are reset to idle.
        """
        self.path = deque()
        if not self.orders:
            self.state = STATE_IDLE
            self.special_case = False
            return
        order = self.orders[0]
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            order.status = "picking_up"
        target = order.cus_pos if self.state == STATE_DELIVERING else order.res_pos
        try:
            self._plan_to(target)
        except ValueError:
            self.path = deque()
        self._record("recovered", order.id, _current_tick())

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "status": self.status_name,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "total_distance": self.total_distance,
        }

    def _accept_order(self, tick: int) -> None:
        """Accept the first queued order and plan the route to the restaurant."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._order_steps = 0
        self._record("accepted_order", order.id, tick)
        self._plan_to(order.res_pos)

    def _advance(self, tick: int) -> None:
        """Consume up to ``speed`` path points, then handle arrivals."""
        budget = self.speed
        while budget > 0 and self.path:
            self.x, self.y = self.path.popleft()
            self.total_distance += 1
            self._order_steps += 1
            budget -= 1
        self._handle_arrivals(tick)

    def _handle_arrivals(self, tick: int) -> None:
        """Perform state transitions for every target reached this tick."""
        while not self.path and self.orders and self.state != STATE_IDLE:
            order = self.orders[0]
            if self.state == STATE_PICKING_UP:
                self.state = STATE_DELIVERING
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id, tick)
                self._plan_to(order.cus_pos)
            else:
                self._complete_order(order, tick)
                return

    def _complete_order(self, order: Any, tick: int) -> None:
        """Finish the active order, release the rider and credit the fee."""
        self.orders.pop(0)
        order.complete(tick, self._order_steps)
        self.state = STATE_IDLE
        self.special_case = False
        self.path.clear()
        self._order_steps = 0
        funds = int(globalvar.get_value("funds", 0))
        globalvar.set_value("funds", funds + DELIVERY_FEE)
        self._record("delivered_to_customer", order.id, tick)

    def _plan_to(self, goal: Tuple[int, int]) -> None:
        """Plan a street route to ``goal`` and update the straight-line flag."""
        self.path = deque(self.planner.plan((self.x, self.y), goal))
        self.special_case = self.x == goal[0] or self.y == goal[1]

    def _record(self, event: str, order_id: Optional[int], tick: Optional[int] = None) -> None:
        """Append an entry to the rider's event log."""
        if tick is None:
            tick = _current_tick()
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": tick,
                "x": self.x,
                "y": self.y,
            }
        )
