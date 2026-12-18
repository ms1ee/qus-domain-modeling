"""Rider model: state machine, street-based movement and event logging."""

import logging
from typing import Dict, List, Set, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES: Dict[int, str] = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

INITIAL_X = 435
INITIAL_Y = 385
DEFAULT_SPEED = 10
MAX_TRAIL_POINTS = 200


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Distance units travelled per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; ``orders[0]`` is the one being served.
        special_case: True when the current leg is a straight line
            (target directly above/below or beside the rider).
        path: Remaining waypoints for the current leg.
        log: Status change records (dicts with "event", "order_id", ...).
        trail: Recent positions used for map display.
        total_distance: Total distance travelled.
    """

    def __init__(
        self,
        rider_id: int,
        speed: int = DEFAULT_SPEED,
        x: int = INITIAL_X,
        y: int = INITIAL_Y,
    ) -> None:
        """Create a rider at the initial position with status idle.

        Args:
            rider_id: Unique identifier.
            speed: Units travelled per tick.
            x: Starting x coordinate.
            y: Starting y coordinate.
        """
        self.rider_id: int = int(rider_id)
        self.x: int = int(x)
        self.y: int = int(y)
        self.speed: int = int(speed)
        self.state: int = IDLE
        self.orders: list = []
        self.special_case: bool = False
        self.path: List[Tuple[int, int]] = []
        self.log: List[dict] = []
        self.trail: List[Tuple[int, int]] = [(self.x, self.y)]
        self.total_distance: int = 0
        self._record("spawn", None)
        logger.debug("Rider %d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles acceptance of a new order (idle -> picking up), movement
        along the planned route, arrival at the restaurant (picking up ->
        delivering) and delivery completion (delivering -> idle or next order).
        """
        if self.state == IDLE:
            if not self.orders:
                return
            self._start_pickup()

        budget = self.speed
        moved = 0
        while budget > 0 and self.path:
            wx, wy = self.path[0]
            dist = abs(wx - self.x) + abs(wy - self.y)
            if dist == 0:
                self.path.pop(0)
                continue
            step = min(budget, dist)
            done = self._advance_towards(wx, wy, step)
            budget -= done
            moved += done
            if self.position == (wx, wy):
                self.path.pop(0)

        if moved:
            self.total_distance += moved
            self.orders[0].distance += moved
            self._append_trail()

        self._process_arrivals()

    def _advance_towards(self, wx: int, wy: int, step: int) -> int:
        """Move up to ``step`` units along the axis towards ``(wx, wy)``.

        Returns:
            The number of units actually moved.
        """
        if self.x != wx:
            delta = wx - self.x
            amount = min(step, abs(delta))
            self.x += amount if delta > 0 else -amount
            return amount
        delta = wy - self.y
        amount = min(step, abs(delta))
        self.y += amount if delta > 0 else -amount
        return amount

    def _start_pickup(self) -> None:
        """Begin the pickup leg for ``orders[0]``."""
        order = self.orders[0]
        goal = order.res_pos
        self.state = PICKING_UP
        order.mark_picking_up()
        self.path = PathPlanner.plan_route(self.position, goal, self._occupied_by_others())
        self.special_case = PathPlanner.is_straight(self.position, goal)
        self._record("accepted_order", order.id)

    def _process_arrivals(self) -> None:
        """Apply state transitions whenever the current leg is finished."""
        while not self.path and self.orders and self.state != IDLE:
            order = self.orders[0]
            if self.state == PICKING_UP:
                self.state = DELIVERING
                order.mark_delivering()
                self._record("arrived_at_merchant", order.id)
                goal = order.cus_pos
                self.path = PathPlanner.plan_route(
                    self.position, goal, self._occupied_by_others()
                )
                self.special_case = PathPlanner.is_straight(self.position, goal)
            elif self.state == DELIVERING:
                self._complete_order()
            else:
                break

    def _complete_order(self) -> None:
        """Finish the current delivery and release the rider."""
        order = self.orders.pop(0)
        order.complete(int(globalvar.get_value("tick", 0)))
        self._record("delivered_to_customer", order.id)
        if self.orders:
            self._start_pickup()
        else:
            self.state = IDLE
            self.special_case = False
            self.path = []

    def _occupied_by_others(self) -> Set[Tuple[int, int]]:
        """Return the positions of all other riders (for conflict avoidance)."""
        riders = globalvar.get_value("riders", []) or []
        return {r.position for r in riders if r is not self}

    def _append_trail(self) -> None:
        """Record the current position, keeping only the most recent points."""
        self.trail.append(self.position)
        if len(self.trail) > MAX_TRAIL_POINTS:
            del self.trail[: len(self.trail) - MAX_TRAIL_POINTS]

    def _record(self, event: str, order_id) -> None:
        """Append a status change entry to the rider log.

        Args:
            event: One of spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer.
            order_id: Related order identifier or None.
        """
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "time": int(globalvar.get_value("tick", 0)),
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )
