"""Rider model: state machine, street-grid movement and event logging.

Rider states:
    0 idle, 1 picking up (heading to the restaurant),
    2 delivering (heading to the customer).

Events appended to ``Rider.log`` (each entry is a dict with the keys
``event`` and ``order_id`` plus position, state and tick information):
    spawn, accepted_order, arrived_at_merchant, delivered_to_customer,
    recovered
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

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

DEFAULT_SPEED = 10
MAX_LOG_ENTRIES = 2000
SPAWN_CELLS = 64


def spawn_point_for(rider_id: int) -> Tuple[int, int]:
    """Return the initial road position for a rider.

    Riders are spread over the 8x8 cells: each rider starts at the midpoint
    of a horizontal street segment inside a cell. The point lies on a road
    (y is an integer hundred) and is not a restaurant/customer location
    (x is not an integer hundred).

    Args:
        rider_id: The rider's unique identifier.

    Returns:
        Tuple ``(x, y)`` of the spawn point.
    """
    cell = int(rider_id) % SPAWN_CELLS
    col = cell % 8
    row = cell // 8
    return col * 100 + 50, row * 100


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current coordinates (always on a street).
        speed: Distance units travelled per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Orders assigned to this rider (active and not yet done).
        special_case: True while the rider is on the same row or column
            as its current target (direct above/below/beside move).
        path: Remaining waypoints for the current leg.
        log: Chronological list of status-change records.
        distance_travelled: Total distance moved by the rider.
    """

    def __init__(
        self,
        rider_id: int,
        x: Optional[int] = None,
        y: Optional[int] = None,
        speed: Optional[int] = None,
    ) -> None:
        """Create a rider placed on a road.

        Args:
            rider_id: Unique identifier supplied by the system manager.
            x: Optional starting x coordinate (snapped onto a street).
            y: Optional starting y coordinate (snapped onto a street).
            speed: Optional speed; defaults to the configured rider speed.

        Raises:
            ValueError: If the speed is not positive.
        """
        config = globalvar.get_value("config", {}) or {}
        if x is None or y is None:
            x, y = spawn_point_for(rider_id)
        self.rider_id = int(rider_id)
        self.x, self.y = PathPlanner.snap_to_road(int(x), int(y))
        if speed is None:
            speed = config.get("rider_speed", DEFAULT_SPEED)
        self.speed = int(speed)
        if self.speed <= 0:
            raise ValueError("Rider speed must be a positive integer.")
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.path: List[Tuple[int, int]] = []
        self.log: List[Dict[str, Any]] = []
        self.distance_travelled = 0
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    def pos(self) -> Tuple[int, int]:
        """Return the current position as a tuple."""
        return self.x, self.y

    def state_name(self) -> str:
        """Return a human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self) -> Any:
        """Return the first order that is not yet completed, or None."""
        for order in self.orders:
            if order.status != "completed":
                return order
        return None

    def active_order_count(self) -> int:
        """Return the number of orders not yet completed."""
        return sum(1 for order in self.orders if order.status != "completed")

    def is_available(self) -> bool:
        """Return True if the rider is idle and has no pending orders."""
        return self.state == STATE_IDLE and self.active_order_count() == 0

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the state transitions:
            idle -> picking up when an order is accepted,
            picking up -> delivering on reaching the restaurant,
            delivering -> idle on delivering to the customer.

        Arrival is decided by position: when the rider stands on its
        current target, the corresponding transition happens.
        """
        if self.state == STATE_IDLE:
            order = self.current_order()
            if order is None:
                return
            self._accept(order)

        guard = 0
        while self.state != STATE_IDLE and guard < 5:
            order = self.current_order()
            if order is None:
                self._reset_idle()
                break
            target = self._target(order)
            if self.pos() == target:
                self._on_arrival()
                guard += 1
                continue
            if not self.path or self.path[-1] != target:
                self._plan_to(target)
            self._travel()
            if self.pos() != target:
                break
            guard += 1

    def recover(self) -> None:
        """Reset the rider after an unexpected error.

        Clears the path, returns the rider to idle and marks unfinished
        orders as assigned so they are picked up again on the next tick.
        """
        self._reset_idle()
        for order in self.orders:
            if order.status != "completed":
                order.status = "assigned"
        self._record("recovered", None)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _now(self) -> int:
        return int(globalvar.get_value("tick", 0))

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an event record to the rider log (bounded in size)."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "rider_id": self.rider_id,
                "tick": self._now(),
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[0]

    def _reset_idle(self) -> None:
        """Return the rider to the idle state without touching orders."""
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False

    def _target(self, order: Any) -> Tuple[int, int]:
        """Return the current destination for the rider's state."""
        if self.state == STATE_PICKING_UP:
            return tuple(order.res_pos)
        return tuple(order.cus_pos)

    def _plan_to(self, target: Tuple[int, int]) -> None:
        """Compute the street path to ``target`` and update special_case."""
        self.path = PathPlanner.plan(self.pos(), target)
        self.special_case = self.x == target[0] or self.y == target[1]

    def _accept(self, order: Any) -> None:
        """Accept an order and start heading to the restaurant."""
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        order.accepted_tick = self._now()
        self._plan_to(order.res_pos)
        self._record("accepted_order", order.id)

    def _travel(self) -> None:
        """Move along the current path using up to ``speed`` units."""
        remaining = self.speed
        moved_total = 0
        while remaining > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx == 0 and dy == 0:
                self.path.pop(0)
                continue
            move_x = min(remaining, abs(dx))
            if move_x:
                self.x += move_x if dx > 0 else -move_x
                remaining -= move_x
            move_y = min(remaining, abs(dy))
            if move_y:
                self.y += move_y if dy > 0 else -move_y
                remaining -= move_y
            moved = move_x + move_y
            moved_total += moved
            if (self.x, self.y) == (tx, ty):
                self.path.pop(0)
            if moved == 0:
                break
        if moved_total:
            self.distance_travelled += moved_total
            order = self.current_order()
            if order is not None:
                order.distance_travelled += moved_total

    def _on_arrival(self) -> None:
        """Handle reaching the current target (restaurant or customer)."""
        order = self.current_order()
        if order is None:
            self._reset_idle()
            return
        now = self._now()
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            order.picked_tick = now
            self.path = []
            self._plan_to(order.cus_pos)
            self._record("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            order.complete(now)
            self.orders.remove(order)
            self._reset_idle()
            self._record("delivered_to_customer", order.id)
