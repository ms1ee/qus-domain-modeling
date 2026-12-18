"""Rider entity: position, state machine, route following and event log."""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from config import CELL_SIZE
from geometry import Point, is_intersection
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

DEFAULT_SPEED = 10

# Initial road position for every new rider: the center of the first grid
# cell, following ``center = (grid // 100) * 100 + 50``. It is a road point,
# never a restaurant/customer location (integer hundreds).
SPAWN_POINT: Point = (CELL_SIZE // 2, CELL_SIZE // 2)


class Rider:
    """A delivery rider that picks up and delivers orders along streets.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position.
        speed: Movement in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned order objects (processed in order).
        special_case: True while the rider is off an intersection.
        path: Remaining waypoints of the current route.
        log: Event records with keys event, order_id, time, x, y, state.
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2
    STATE_NAMES = {0: "idle", 1: "picking_up", 2: "delivering"}

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the spawn point with status idle.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = rider_id
        config = globalvar.get_value("config", {}) or {}
        self.speed = int(config.get("rider_speed", DEFAULT_SPEED))
        self.x, self.y = SPAWN_POINT
        self.state = Rider.IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.path: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self.distance_travelled = 0
        self._planner = PathPlanner()
        self._update_special_case()
        self._record("spawn", None)

    @property
    def state_name(self) -> str:
        """Human-readable name of the current state."""
        return Rider.STATE_NAMES.get(self.state, "unknown")

    @property
    def position(self) -> Point:
        """Current (x, y) position."""
        return (self.x, self.y)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a timestamped event to the rider log."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "time": globalvar.get_value("tick", 0),
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def _update_special_case(self) -> None:
        """Flag riders positioned off an intersection."""
        self.special_case = not is_intersection(self.position)

    def _occupied_nodes(self) -> List[Point]:
        """Intersections occupied by other riders (for congestion avoidance)."""
        result = []
        for rider in globalvar.get_value("riders", []) or []:
            if rider is not self and is_intersection(rider.position):
                result.append(rider.position)
        return result

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles idle → picking up (order accepted), picking up → delivering
        (arrival at restaurant) and delivering → idle (delivery complete).
        """
        if not self.orders:
            if self.state != Rider.IDLE:
                logger.warning("Rider %s had no orders; resetting to idle", self.rider_id)
                self.state = Rider.IDLE
                self.path = []
            self._update_special_case()
            return

        if self.state == Rider.IDLE:
            self._accept_next_order()

        order = self.orders[0]
        target = order.res_pos if self.state == Rider.PICKING_UP else order.cus_pos
        if self.position != tuple(target):
            if not self.path:
                self.path = self._planner.plan(self.position, target, self._occupied_nodes())
            self._walk()
        if self.position == tuple(target):
            self._handle_arrival(order)
        self._update_special_case()

    def _accept_next_order(self) -> None:
        """Start the pickup leg for the first assigned order."""
        order = self.orders[0]
        self.state = Rider.PICKING_UP
        self.path = []
        order.status = "picking_up"
        self._record("accepted_order", order.id)

    def _walk(self) -> None:
        """Move along the current route using this rider's speed."""
        if not self.path:
            return
        (self.x, self.y), self.path, moved = PathPlanner.walk(
            self.position, self.path, self.speed
        )
        self.distance_travelled += moved

    def _handle_arrival(self, order: Any) -> None:
        """Apply state transitions when the rider reaches a location."""
        if self.state == Rider.PICKING_UP:
            self.state = Rider.DELIVERING
            self.path = []
            order.status = "delivering"
            order.pickup_time = globalvar.get_value("tick", 0)
            self._record("arrived_at_merchant", order.id)
        elif self.state == Rider.DELIVERING:
            order.complete(globalvar.get_value("tick", 0))
            self.orders.remove(order)
            self.state = Rider.IDLE
            self.path = []
            config = globalvar.get_value("config", {}) or {}
            globalvar.set_value(
                "funds", globalvar.get_value("funds", 0) + int(config.get("order_fee", 30))
            )
            self._record("delivered_to_customer", order.id)

    def recover(self) -> None:
        """Restore a consistent state after an unexpected error."""
        self.path = []
        if not self.orders:
            self.state = Rider.IDLE
        elif self.orders[0].pickup_time is not None:
            self.state = Rider.DELIVERING
        else:
            self.state = Rider.PICKING_UP
        self._update_special_case()

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the rider for JSON export."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
        }
