"""Rider model: state machine, movement and order execution.

Rider lifecycle per order:

    IDLE (0) --accepted_order--> PICKING_UP (1)
    PICKING_UP (1) --arrived_at_merchant--> DELIVERING (2)
    DELIVERING (2) --delivered_to_customer--> IDLE (0)

An order is assigned by appending it to ``rider.orders``. The next call to
``move()`` on an idle rider accepts it and starts the route to the restaurant.
Riders spawn on interior mid-block road points (not on restaurant/customer
points and not on the outer boundary streets).
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

from globalvar import get_value
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_SPEED = 10
MAX_YIELD_TICKS = 3
MAX_LOG_ENTRIES = 5000

_planner = PathPlanner()


def _now() -> int:
    """Return the current simulated tick."""
    return int(get_value("current_tick") or 0)


def _all_riders() -> List["Rider"]:
    """Return the shared rider list."""
    return get_value("riders") or []


def _road_spawn_points() -> List[Tuple[int, int]]:
    """Return interior mid-block road points where riders may be placed.

    A point qualifies when it lies on an interior street (one coordinate is a
    multiple of 100 and the other is halfway between two streets), so it is
    never a restaurant/customer intersection and never on the map boundary.
    """
    horizontal = [(x + 50, y) for y in range(100, 701, 100) for x in range(0, 701, 100)]
    vertical = [(x, y + 50) for x in range(100, 701, 100) for y in range(0, 701, 100)]
    return horizontal + vertical


def _pick_spawn_point(rider_id: int) -> Tuple[int, int]:
    """Choose a deterministic mid-block road point as the starting location.

    Args:
        rider_id: Identifier of the rider being created.

    Returns:
        An (x, y) point lying on an interior street.
    """
    points = _road_spawn_points()
    return points[(int(rider_id) - 1) % len(points)]


class Rider:
    """A delivery rider moving along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the one being executed.
        special_case: True while on a straight (same row/column) route.
        path: Remaining points on the current route.
        completed_orders: Orders this rider has delivered.
        log: Status records with keys including ``event`` and ``order_id``.
        distance_travelled: Total distance moved in units.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a road in the idle state.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = rider_id
        self.x, self.y = _pick_spawn_point(rider_id)
        speed = get_value("rider_speed") or DEFAULT_SPEED
        self.speed = max(1, int(speed))
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.path: List[Tuple[int, int]] = []
        self.completed_orders: List[Any] = []
        self.log: List[Dict[str, Any]] = []
        self.distance_travelled = 0
        self.yield_ticks = 0
        self._log("spawn", None)
        logger.info("Rider %d spawned at (%d, %d)", rider_id, self.x, self.y)

    def position(self) -> Tuple[int, int]:
        """Return the current (x, y) position."""
        return self.x, self.y

    def current_order(self) -> Optional[Any]:
        """Return the order being executed, or None if the rider has none."""
        return self.orders[0] if self.orders else None

    def state_name(self) -> str:
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def _log(self, event: str, order_id: Optional[int]) -> None:
        """Append a status record and cap the log length to bound memory."""
        self.log.append(
            {
                "time": _now(),
                "rider_id": self.rider_id,
                "order_id": order_id,
                "event": event,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]

    def move(self) -> None:
        """Advance this rider by one tick.

        Handles state transitions (accept order, arrive at restaurant, deliver)
        and moves up to ``speed`` units along the street toward the next point.
        """
        if self.state == STATE_IDLE:
            self._accept_next_order()
            return
        if not self.path:
            self._arrive_at_stop()
            return

        next_node = self.path[0]
        if self.yield_ticks < MAX_YIELD_TICKS and _planner.should_yield(
            self, next_node, _all_riders()
        ):
            self.yield_ticks += 1
            return
        self.yield_ticks = 0

        order = self.current_order()
        nx, ny, moved = _planner.step_towards(self.x, self.y, next_node, self.speed)
        self.x, self.y = nx, ny
        self.distance_travelled += moved
        if order is not None:
            order.distance += moved

        if (self.x, self.y) == tuple(next_node):
            self.path.pop(0)
            if not self.path:
                self._arrive_at_stop()

    def _accept_next_order(self) -> None:
        """Accept the first assigned order and start the route to the restaurant.

        Orders are assigned by appending them to ``self.orders``; an order that
        is still "pending" or already "assigned" is accepted here.
        """
        if not self.orders:
            return
        order = self.orders[0]
        if order.status not in ("pending", "assigned"):
            return
        if order.rider_id is None:
            order.rider_id = self.rider_id
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._log("accepted_order", order.id)
        self.path = _planner.plan_route((self.x, self.y), [order.res_pos])
        self.special_case = _planner.is_straight((self.x, self.y), order.res_pos)
        logger.info("Rider %d accepted order %d", self.rider_id, order.id)
        if not self.path:
            self._arrive_at_stop()

    def _arrive_at_stop(self) -> None:
        """Handle arrival at the current destination (restaurant or customer)."""
        order = self.current_order()
        if order is None:
            self.state = STATE_IDLE
            self.path = []
            self.special_case = False
            return
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self._log("arrived_at_merchant", order.id)
            self.path = _planner.plan_route((self.x, self.y), [order.cus_pos])
            self.special_case = _planner.is_straight((self.x, self.y), order.cus_pos)
            if not self.path:
                self._arrive_at_stop()
        elif self.state == STATE_DELIVERING:
            self._complete_order(order)

    def _complete_order(self, order: Any) -> None:
        """Finish the active order, record efficiency data and release the rider."""
        now = _now()
        order.status = "completed"
        order.completion_time = now
        order.time_taken = now - order.start_time
        self._log("delivered_to_customer", order.id)
        self.orders.pop(0)
        self.completed_orders.append(order)
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False
        self.yield_ticks = 0
        logger.info(
            "Rider %d completed order %d in %d ticks",
            self.rider_id,
            order.id,
            order.time_taken,
        )

    def reset_after_error(self) -> None:
        """Recover a rider whose state became inconsistent after an exception."""
        self.path = []
        self.yield_ticks = 0
        self.special_case = False
        if self.orders:
            status = self.orders[0].status
            if status == "picking_up":
                self.state = STATE_PICKING_UP
            elif status == "delivering":
                self.state = STATE_DELIVERING
            else:
                self.state = STATE_IDLE
                self.orders[0].status = "assigned"
        else:
            self.state = STATE_IDLE
        self._log("recovered", self.current_order().id if self.orders else None)
