"""Rider entity: state machine, street movement and event logging."""

import logging
from collections import deque
from typing import Any, Deque, Dict, List, Tuple

from globalvar import DEFAULT_CONFIG, get_value, set_value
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
MAX_BLOCKED_TICKS = 3

# Starting point: an interior street intersection (on the road network,
# away from the map edges and clear of the restaurant/customer cell centers).
INITIAL_POSITION: Tuple[int, int] = (200, 200)

Point = Tuple[int, int]


class Rider:
    """A delivery rider that moves along streets and executes assigned orders.

    Orders are assigned by appending them to ``rider.orders``. The state
    machine is advanced by ``move()``, which is called once per simulated tick:

        Idle (0) -> Picking Up (1) -> Delivering (2) -> Idle (0)

    Attributes:
        rider_id: Unique identifier.
        x, y: Current integer coordinates on the street grid.
        speed: Movement in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True while following a straight-line (same row/column) route.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a road point in an idle state.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        config = get_value("config", DEFAULT_CONFIG)
        self.rider_id = int(rider_id)
        self.planner = PathPlanner()
        self.speed = int(config.get("rider_speed", DEFAULT_CONFIG["rider_speed"]))
        self.x, self.y = INITIAL_POSITION
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.route: Deque[Point] = deque()
        self.blocked_ticks = 0
        self.order_distance = 0
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Current (x, y) position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def is_idle(self) -> bool:
        """Return True if the rider has no assigned orders."""
        return not self.orders

    def move(self) -> None:
        """Advance the rider by one simulated tick.

        Handles the state transitions (accepting an order, arriving at the
        restaurant, delivering to the customer), moves up to ``speed`` units
        along the current route, and records log entries for key events.
        """
        if not self.orders:
            if self.state != STATE_IDLE or self.route:
                self.recover()
            return

        if self.state == STATE_IDLE:
            self._start_pickup()

        self._advance()

        if self.state == STATE_PICKING_UP and not self.route:
            self._arrive_at_merchant()
        if self.state == STATE_DELIVERING and not self.route:
            self._deliver()

    def recover(self) -> None:
        """Reset the rider to a consistent idle state after an inconsistency.

        Orders are kept; the pickup route is rebuilt on the next tick.
        """
        logger.warning("Recovering rider %s from inconsistent state", self.rider_id)
        self.route.clear()
        self.blocked_ticks = 0
        self.special_case = False
        self.state = STATE_IDLE

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the rider for persistence."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
        }

    def _now(self) -> int:
        """Return the current simulated time."""
        return int(get_value("simulated_time", 0))

    def _record(self, event: str, order_id: Any) -> None:
        """Append an event entry to the rider log."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "time": self._now(),
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def _start_pickup(self) -> None:
        """Accept the first order and plan the route to the restaurant."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        self.order_distance = 0
        self.blocked_ticks = 0
        self.route = deque(self.planner.plan_path(self.position, order.pickup_node))
        self.special_case = self.planner.is_straight_line(self.position, order.pickup_node)
        order.set_status("picking_up")
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self) -> None:
        """Handle arrival at the restaurant and plan the route to the customer."""
        order = self.orders[0]
        self.state = STATE_DELIVERING
        self.blocked_ticks = 0
        self.route = deque(self.planner.plan_path(self.position, order.delivery_node))
        self.special_case = self.planner.is_straight_line(self.position, order.delivery_node)
        order.set_status("delivering")
        self._record("arrived_at_merchant", order.id)

    def _deliver(self) -> None:
        """Complete the active order, release the rider and pay the delivery fee."""
        order = self.orders.pop(0)
        order.complete(self._now(), self.order_distance)
        self.state = STATE_IDLE
        self.route.clear()
        self.special_case = False
        self.blocked_ticks = 0
        self.order_distance = 0
        config = get_value("config", DEFAULT_CONFIG)
        set_value("funds", int(get_value("funds", 0)) + int(config.get("delivery_fee", 0)))
        self._record("delivered_to_customer", order.id)

    def _advance(self) -> None:
        """Move up to ``speed`` unit steps along the route.

        A rider yields for up to ``MAX_BLOCKED_TICKS`` ticks when the next
        cell is occupied by another rider, then proceeds to avoid deadlock.
        """
        if not self.route:
            return
        occupied = self._occupied_positions()
        for _ in range(self.speed):
            if not self.route:
                break
            next_point = self.route[0]
            if next_point in occupied and self.blocked_ticks < MAX_BLOCKED_TICKS:
                self.blocked_ticks += 1
                return
            self.route.popleft()
            self.x, self.y = next_point
            self.order_distance += 1
            self.blocked_ticks = 0

    def _occupied_positions(self) -> set:
        """Return the set of positions currently held by other riders."""
        riders = get_value("riders", []) or []
        return {rider.position for rider in riders if rider is not self}
