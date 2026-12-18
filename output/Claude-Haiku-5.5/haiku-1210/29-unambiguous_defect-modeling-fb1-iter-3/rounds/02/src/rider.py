"""Rider model: position, state machine and movement along streets."""

import logging
from typing import Any, Dict, List, Tuple

from globalvar import get_value
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

Point = Tuple[int, int]

DEFAULT_SPEED = 50
STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

_PLANNER = PathPlanner()
_ROAD_NODES = _PLANNER.road_nodes()


def _start_position(rider_id: int) -> Point:
    """Return a deterministic starting intersection for a rider.

    Riders are spread across the street intersections so that they do not
    all start at the same spot.
    """
    index = ((rider_id - 1) * 7) % len(_ROAD_NODES)
    return _ROAD_NODES[index]


class Rider:
    """A delivery rider that serves orders along the street grid.

    State machine (one transition at most per tick):
        IDLE (0) -> PICKING_UP (1) when an order is accepted,
        PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant,
        DELIVERING (2) -> PICKING_UP (1) for the next queued order, or
        DELIVERING (2) -> IDLE (0) when no orders remain, on delivery.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Distance covered per tick.
        state: Integer state (0 idle, 1 picking up, 2 delivering).
        orders: Assigned orders; ``orders[0]`` is the one being served.
        special_case: True while the rider is off the street grid
            (e.g. on the final approach into a restaurant/customer cell).
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int, speed: int = DEFAULT_SPEED) -> None:
        """Create a rider on a street intersection in the idle state.

        Args:
            rider_id: Unique positive integer identifier.
            speed: Distance units covered per tick (positive).

        Raises:
            ValueError: If ``rider_id`` or ``speed`` is invalid.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) or rider_id <= 0:
            raise ValueError("rider_id must be a positive integer.")
        if isinstance(speed, bool) or not isinstance(speed, int) or speed <= 0:
            raise ValueError("speed must be a positive integer.")
        self.rider_id = rider_id
        self.x, self.y = _start_position(rider_id)
        self.speed = speed
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._target: Any = None
        self._path: List[Point] = []
        self._record("spawn", None)
        logger.info("Rider %d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    @property
    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    def _record(self, event: str, order_id: Any) -> None:
        """Append a status-change entry to the rider log."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": int(get_value("current_tick", 0) or 0),
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )
        logger.debug("Rider %d event %s order=%s", self.rider_id, event, order_id)

    def _set_target(self, goal: Point) -> None:
        """Set the movement goal, re-planning the path only when it changes."""
        if goal != self._target:
            self._target = goal
            self._path = _PLANNER.plan((self.x, self.y), goal)

    def _advance(self, budget: int) -> int:
        """Move along the current path using up to ``budget`` distance units.

        Returns:
            The unused budget after moving.
        """
        while budget > 0 and self._path:
            tx, ty = self._path[0]
            dx, dy = tx - self.x, ty - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = tx, ty
                self._path.pop(0)
                budget -= dist
                continue
            step_x = min(budget, abs(dx))
            if step_x:
                self.x += step_x if dx > 0 else -step_x
                budget -= step_x
            step_y = min(budget, abs(dy))
            if step_y:
                self.y += step_y if dy > 0 else -step_y
                budget -= step_y
            break
        return budget

    def _step(self) -> None:
        """Perform at most one state transition or one movement step."""
        tick = int(get_value("current_tick", 0) or 0)

        if not self.orders:
            self.state = STATE_IDLE
            self._target = None
            self._path = []
            return

        order = self.orders[0]

        if not order.accepted:
            # Accept the order: start heading to the restaurant this tick.
            order.accept()
            self.state = STATE_PICKING_UP
            self._record("accepted_order", order.id)
            self._set_target(order.restaurant)
            return

        if not order.picked_up:
            self.state = STATE_PICKING_UP
            self._set_target(order.restaurant)
            self._advance(self.speed)
            if self._path:
                return
            # Arrived at the restaurant.
            order.mark_picked_up()
            self.state = STATE_DELIVERING
            self._record("arrived_at_merchant", order.id)
            self._set_target(order.customer)
            return

        # Picked up: travelling to the customer.
        self.state = STATE_DELIVERING
        self._set_target(order.customer)
        self._advance(self.speed)
        if self._path:
            return
        # Delivered.
        order.complete(tick)
        self._record("delivered_to_customer", order.id)
        self.orders.pop(0)
        self._target = None
        self._path = []
        self.state = STATE_PICKING_UP if self.orders else STATE_IDLE

    def move(self) -> None:
        """Advance the rider by one tick.

        Each call performs at most one state transition (accept, arrive at
        restaurant, or deliver) or one movement step along the planned path.
        Riders may share streets; they never block each other, which avoids
        deadlock.
        """
        self._step()
        self.special_case = not _PLANNER.is_road(self.x, self.y)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": list(self.log),
        }
