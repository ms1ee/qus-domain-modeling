"""Rider entity: state machine, movement along streets and status logging.

State transitions:
    Idle (0) -> Picking Up (1) when an order is appended to ``orders``.
    Picking Up (1) -> Delivering (2) after arriving at the restaurant.
    Delivering (2) -> Idle (0) after delivering the last order.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

from globalvar import get_config, get_value, set_value
from path_planner import PathPlanner

LOGGER = logging.getLogger(__name__)

Point = Tuple[int, int]

SPAWN_POSITION: Point = (50, 50)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

ORDER_PENDING = "pending"
ORDER_ASSIGNED = "assigned"
ORDER_PICKED_UP = "picked_up"

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


def current_tick() -> int:
    """Return the simulated tick stored in the global store."""
    tick = get_value("current_tick")
    return tick if isinstance(tick, int) else 0


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders (Order objects).
        special_case: True when the current target lies directly above or
            below / left or right of the rider on the same grid line.
        log: Status records, each a dict with keys "event" and "order_id"
            (plus time, position and state).
        route: Remaining waypoints of the current route.
        target: Current target point or None when idle.
        target_order: Order associated with the current target.
        wait_ticks: Consecutive ticks spent yielding to another rider.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the centre of the first grid cell and log its spawn.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = SPAWN_POSITION
        self.speed = int(get_config("default_speed", 10))
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.route: List[Point] = []
        self.target: Optional[Point] = None
        self.target_order: Any = None
        self.wait_ticks = 0
        self._accepted_ids: set = set()
        self._planner = PathPlanner()
        self._record(EVENT_SPAWN, None)

    def __repr__(self) -> str:
        return (
            f"Rider(rider_id={self.rider_id}, x={self.x}, y={self.y}, "
            f"state={self.state})"
        )

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return self.x, self.y

    def is_idle(self) -> bool:
        """Return True if the rider is idle."""
        return self.state == STATE_IDLE

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES.get(self.state, "unknown"),
            "special_case": self.special_case,
            "orders": [{"order_id": o.id, "status": o.status} for o in self.orders],
        }

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles accepted-order logging, target selection, movement along the
        planned route and arrival events at restaurants and customers.
        """
        self._log_new_acceptances()
        if self.target is None:
            self._select_target()
            if self.target is None:
                return
        if self.route:
            self._advance()
        if not self.route and self.position == self.target:
            self._arrive()

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status record to the rider log."""
        self.log.append(
            {
                "time": current_tick(),
                "event": event,
                "order_id": order_id,
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def _log_new_acceptances(self) -> None:
        """Accept newly appended orders and log an "accepted_order" event.

        An order appended to ``orders`` is considered assigned to this rider,
        so a pending order is marked as assigned here.
        """
        for order in self.orders:
            if order.status == ORDER_PENDING:
                order.assign_to(self.rider_id)
            if order.status == ORDER_ASSIGNED and order.id not in self._accepted_ids:
                self._accepted_ids.add(order.id)
                self._record(EVENT_ACCEPTED, order.id)

    def _distance_to(self, point: Point) -> int:
        """Manhattan distance from the rider to ``point``."""
        return abs(point[0] - self.x) + abs(point[1] - self.y)

    def _select_target(self) -> None:
        """Choose the next target: deliveries first, then pickups.

        Multi-destination optimisation: among pending deliveries (or pickups)
        the nearest one is served first. When there is no work the rider
        becomes idle.
        """
        picked = [o for o in self.orders if o.status == ORDER_PICKED_UP]
        assigned = [
            o for o in self.orders if o.status in (ORDER_PENDING, ORDER_ASSIGNED)
        ]
        if picked:
            order = min(picked, key=lambda o: self._distance_to(o.customer))
            self.state = STATE_DELIVERING
            target = order.customer
        elif assigned:
            order = min(assigned, key=lambda o: self._distance_to(o.restaurant))
            self.state = STATE_PICKING_UP
            target = order.restaurant
        else:
            self.state = STATE_IDLE
            self.target = None
            self.target_order = None
            self.route = []
            self.special_case = False
            return
        self.target = target
        self.target_order = order
        self.route = self._planner.plan(self.position, target)
        self.special_case = self.x == target[0] or self.y == target[1]

    def _arrive(self) -> None:
        """Handle arrival at the current target and pick the next one."""
        order = self.target_order
        if order is None:
            self.target = None
            return
        if self.state == STATE_PICKING_UP:
            order.mark_picked_up()
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
        elif self.state == STATE_DELIVERING:
            order.complete(current_tick())
            if order in self.orders:
                self.orders.remove(order)
            self._accepted_ids.discard(order.id)
            fee = int(get_config("delivery_fee", 100))
            set_value("funds", (get_value("funds") or 0) + fee)
            self._record(EVENT_DELIVERED, order.id)
            LOGGER.info("Rider %d delivered order %d", self.rider_id, order.id)
        self.target = None
        self.target_order = None
        self.route = []
        self._select_target()

    def _next_node_occupied(self) -> bool:
        """Return True if another rider occupies the next waypoint."""
        if not self.route:
            return False
        nx, ny = self.route[0]
        for other in get_value("riders") or []:
            if other is not self and other.x == nx and other.y == ny:
                return True
        return False

    def _advance(self) -> None:
        """Move up to ``speed`` units along the route, yielding if blocked."""
        max_wait = int(get_config("max_wait_ticks", 3))
        if self._next_node_occupied() and self.wait_ticks < max_wait:
            self.wait_ticks += 1
            return
        self.wait_ticks = 0
        remaining = self.speed
        while remaining > 0 and self.route:
            nx, ny = self.route[0]
            if (self.x, self.y) == (nx, ny):
                self.route.pop(0)
                continue
            dx = nx - self.x
            dy = ny - self.y
            if dx != 0:
                step = min(abs(dx), remaining)
                self.x += step if dx > 0 else -step
            else:
                step = min(abs(dy), remaining)
                self.y += step if dy > 0 else -step
            remaining -= step
            if (self.x, self.y) == (nx, ny):
                self.route.pop(0)
