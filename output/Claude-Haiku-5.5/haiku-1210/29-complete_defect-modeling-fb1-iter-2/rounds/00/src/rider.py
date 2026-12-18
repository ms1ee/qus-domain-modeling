"""Rider model: state machine, movement and order execution.

Rider states:
    0 = idle, 1 = picking up (en route to restaurant),
    2 = delivering (en route to customer).

Lifecycle events recorded in ``Rider.log``:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer"
"""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Set

import globalvar
from config import CONFIG
from order_model import Order
from path_planner import Point, PathPlanner

LOGGER = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES: Dict[int, str] = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

_PLANNER = PathPlanner()


def _now() -> int:
    """Return the current simulated tick."""
    value = globalvar.get_value("simulated_time")
    return int(value) if value is not None else 0


def _busy_positions(exclude: "Rider") -> Set[Point]:
    """Return positions of other riders that are currently not idle."""
    riders = globalvar.get_value("riders") or []
    return {
        (other.x, other.y)
        for other in riders
        if other is not exclude and other.state != IDLE
    }


class Rider:
    """A delivery rider.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; index 0 is the order being served.
        special_case: True while moving in a straight line (directly above,
            below or beside the target).
        route: Remaining waypoints of the current leg.
        distance_travelled: Total distance moved.
        completed_count: Number of delivered orders.
        log: Status change records (dicts with "event" and "order_id").
    """

    def __init__(
        self,
        rider_id: int,
        x: Optional[int] = None,
        y: Optional[int] = None,
        speed: Optional[int] = None,
    ) -> None:
        """Create a rider and record its spawn event.

        Args:
            rider_id: Unique identifier.
            x: Initial X coordinate (defaults to the configured start).
            y: Initial Y coordinate (defaults to the configured start).
            speed: Speed in units per tick (defaults to configuration).
        """
        start_x, start_y = CONFIG["start_position"]
        self.rider_id: int = int(rider_id)
        self.x: int = int(start_x if x is None else x)
        self.y: int = int(start_y if y is None else y)
        default_speed = CONFIG["default_speed"] if speed is None else speed
        self.speed: int = max(1, int(default_speed))
        self.state: int = IDLE
        self.orders: List[Order] = []
        self.special_case: bool = False
        self.route: List[Point] = []
        self.distance_travelled: int = 0
        self.completed_count: int = 0
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None, f"rider #{self.rider_id} recruited")

    @property
    def position(self) -> Point:
        """Current (x, y) position."""
        return self.x, self.y

    def _record(self, event: str, order_id: Optional[int], text: str) -> None:
        """Append a status change record to the log."""
        self.log.append(
            {
                "time": _now(),
                "event": event,
                "order_id": order_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
                "description": text,
            }
        )
        LOGGER.debug("rider %d: %s order=%s", self.rider_id, event, order_id)

    def _plan_to(self, target: Point) -> None:
        """Compute the route to ``target`` avoiding busy positions."""
        self.route = _PLANNER.plan_route(
            self.position, target, _busy_positions(self)
        )
        self.special_case = _PLANNER.is_straight(self.position, target)

    def _accept_order(self, order: Order) -> None:
        """Transition IDLE/next order to picking up and plan the pickup route."""
        self.state = PICKING_UP
        order.status = "picking_up"
        self._record(
            "accepted_order", order.id, f"accepted order #{order.id}"
        )
        self._plan_to(order.res_pos)

    def _arrived_at_merchant(self, order: Order) -> None:
        """Log pickup arrival and start the delivery leg."""
        self._record(
            "arrived_at_merchant",
            order.id,
            f"picked up order #{order.id} at restaurant",
        )
        self.state = DELIVERING
        order.status = "delivering"
        self._plan_to(order.cus_pos)

    def _delivered(self, order: Order) -> None:
        """Complete the order, credit funds and move to the next order."""
        now = _now()
        order.status = "completed"
        order.completion_time = now
        order.time_taken = now - order.start_time
        self.completed_count += 1
        self._record(
            "delivered_to_customer",
            order.id,
            f"delivered order #{order.id} to customer",
        )
        self.orders.pop(0)
        funds = globalvar.get_value("funds") or 0
        globalvar.set_value(
            "funds", int(funds) + int(CONFIG["delivery_fee"])
        )
        self.state = IDLE
        self.route = []
        self.special_case = False
        if self.orders:
            self._accept_order(self.orders[0])

    def _update_stage(self) -> None:
        """Process arrivals while the current leg has no remaining waypoints."""
        while self.orders and not self.route:
            order = self.orders[0]
            if self.state == PICKING_UP:
                if self.position != order.res_pos:
                    self._plan_to(order.res_pos)
                    if self.route:
                        return
                self._arrived_at_merchant(order)
            elif self.state == DELIVERING:
                if self.position != order.cus_pos:
                    self._plan_to(order.cus_pos)
                    if self.route:
                        return
                self._delivered(order)
            else:
                return

    def _travel(self) -> None:
        """Advance up to ``speed`` units along the current route."""
        self.x, self.y, self.route, moved = _PLANNER.advance(
            self.x, self.y, self.route, self.speed
        )
        if moved:
            self.distance_travelled += moved
            if self.orders:
                self.orders[0].distance += moved

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles state transitions (idle -> picking up -> delivering -> idle),
        arrival detection and log entries.
        """
        if not self.orders:
            if self.state != IDLE or self.route:
                self.state = IDLE
                self.route = []
                self.special_case = False
            return
        if self.state == IDLE:
            self._accept_order(self.orders[0])
        self._update_stage()
        if self.route and self.orders:
            self._travel()
            self._update_stage()

    def reset_after_error(self) -> None:
        """Recover from an unexpected error by returning to a clean state.

        Orders are kept; the rider re-accepts its current order on next move.
        """
        self.state = IDLE
        self.route = []
        self.special_case = False

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "completed_count": self.completed_count,
            "distance_travelled": self.distance_travelled,
            "log": self.log,
        }
