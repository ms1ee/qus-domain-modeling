"""Rider model: position, state machine, orders and movement along streets."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import STATUS_COMPLETED, STATUS_DELIVERING, STATUS_PICKING_UP
from path_planner import CELL_SIZE, MAP_SIZE, PathPlanner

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
MAX_STALL_TICKS = 3


def _riders() -> list:
    """Return the global rider list (never None)."""
    return globalvar.get_value("riders", []) or []


def _tick() -> int:
    """Return the current simulated tick."""
    return int(globalvar.get_value("tick", 0))


def _starting_points() -> List[Tuple[int, int]]:
    """Return candidate starting points in a fixed, deterministic order.

    A starting point lies on a street (exactly one coordinate is a multiple
    of 100) and is not a hundreds point (the other coordinate is an odd
    multiple of 50, i.e. the middle of a block). Points are kept inside the
    map interior, away from the boundary.
    """
    points = []
    for a in range(CELL_SIZE, MAP_SIZE - CELL_SIZE + 1, CELL_SIZE):
        for b in range(CELL_SIZE // 2, MAP_SIZE, CELL_SIZE):
            points.append((a, b))   # on a vertical street
    for a in range(CELL_SIZE, MAP_SIZE - CELL_SIZE + 1, CELL_SIZE):
        for b in range(CELL_SIZE // 2, MAP_SIZE, CELL_SIZE):
            points.append((b, a))   # on a horizontal street
    return points


class Rider:
    """A delivery rider.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position on the map. While travelling the rider is
            always on a street; it is at a cell centre only when waiting at a
            restaurant or customer.
        speed: Movement speed in units per tick (default 10).
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True when the rider is in the same column as its
            current target (directly above or below it).
        log: List of ``{"event": str, "order_id": int|None}`` entries.
        history: Detailed status-change records including tick and location.
    """

    def __init__(self, rider_id: int):
        """Create a rider on the first free street midpoint.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        occupied = {(r.x, r.y) for r in _riders()}
        candidates = _starting_points()
        free = [p for p in candidates if p not in occupied]
        self.x, self.y = (free or candidates)[0]
        self.speed = DEFAULT_SPEED
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self.history: List[Dict[str, Any]] = []
        self.route: List[Tuple[int, int]] = []
        self.route_target: Optional[Tuple[int, int]] = None
        self.stall_count = 0
        self._emit("spawn", None)

    @property
    def position(self) -> Tuple[int, int]:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self) -> Optional[Any]:
        """Return the active order (the first in the list), or None."""
        return self.orders[0] if self.orders else None

    def move(self) -> None:
        """Advance the rider by one tick.

        Performs the state transitions:
        idle -> picking up (order accepted),
        picking up -> delivering (arrived at merchant),
        delivering -> idle (delivered to customer, order completed).
        """
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            order = self.orders[0]
            self.state = STATE_PICKING_UP
            order.status = STATUS_PICKING_UP
            self.route = []
            self.route_target = None
            self._emit("accepted_order", order.id)

        if self.state == STATE_PICKING_UP:
            if not self.orders:
                self.state = STATE_IDLE
                return
            order = self.orders[0]
            if self._advance_towards(order.res_pos):
                self.state = STATE_DELIVERING
                order.status = STATUS_DELIVERING
                self.route = []
                self.route_target = None
                self._emit("arrived_at_merchant", order.id)
            return

        if self.state == STATE_DELIVERING:
            if not self.orders:
                self.state = STATE_IDLE
                return
            order = self.orders[0]
            if self._advance_towards(order.cus_pos):
                order.mark_completed(_tick())
                self._emit("delivered_to_customer", order.id)
                self.orders.pop(0)
                self.route = []
                self.route_target = None
                self.state = STATE_IDLE

    def _advance_towards(self, target: Tuple[int, int]) -> bool:
        """Move exactly ``speed`` units along the planned route to ``target``.

        Movement is continuous: the rider consumes its per-tick distance
        budget segment by segment and may stop part-way along a street.

        Returns:
            True if the rider has reached ``target`` after this tick.
        """
        target = (int(target[0]), int(target[1]))
        if self.position == target:
            return True

        if self.route_target != target or not self.route:
            route = PathPlanner.plan_route(self.position, target)
            if route is None:
                logger.error("Rider %s found no route to %s; snapping.",
                             self.rider_id, target)
                self.x, self.y = target
                self.route = []
                self.route_target = None
                return True
            self.route = list(route)
            self.route_target = target
            self.special_case = self.x == target[0]

        budget = int(self.speed)
        while budget > 0 and self.route:
            nxt = self.route[0]
            dx = nxt[0] - self.x
            dy = nxt[1] - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                if self._blocked(nxt) and self.stall_count < MAX_STALL_TICKS:
                    # Yield to the rider occupying the next point for a while.
                    self.stall_count += 1
                    break
                self.stall_count = 0
                self.x, self.y = nxt
                self.route.pop(0)
                budget -= dist
            else:
                # Route segments are axis-aligned, so move along the one
                # axis that differs.
                if dx:
                    self.x += budget if dx > 0 else -budget
                else:
                    self.y += budget if dy > 0 else -budget
                budget = 0
        return self.position == target

    def _blocked(self, point: Tuple[int, int]) -> bool:
        """Return True if another rider occupies ``point``."""
        return any(r is not self and (r.x, r.y) == point for r in _riders())

    def _emit(self, event: str, order_id: Optional[int]) -> None:
        """Record a status change in the log and history."""
        self.log.append({"event": event, "order_id": order_id})
        self.history.append({
            "tick": _tick(),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        logger.info("rider=%s tick=%s event=%s order=%s pos=(%s,%s)",
                    self.rider_id, _tick(), event, order_id, self.x, self.y)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [o.id for o in self.orders],
        }
