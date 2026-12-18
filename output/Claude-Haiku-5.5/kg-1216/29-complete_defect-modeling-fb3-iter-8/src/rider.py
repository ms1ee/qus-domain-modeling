"""Rider model: state machine, route execution and status logging.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (en route to the restaurant)
    2 - delivering (en route to the customer)

Each rider keeps a log of ``dict`` entries with at least the keys ``event``
and ``order_id``. Event names are ``spawn``, ``accepted_order``,
``arrived_at_merchant`` and ``delivered_to_customer``.
"""

import logging
from typing import List, Optional, Tuple

import grid
from globalvar import get_value, set_value
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

DEFAULT_SPEED = 10
DEFAULT_START_X = 100
DEFAULT_START_Y = 100

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

Leg = Tuple[int, int, Optional[str]]


def _current_tick() -> int:
    """Return the current simulation tick (0 if unset)."""
    tick = get_value("current_tick")
    return tick if tick is not None else 0


def _to_legs(points: List[Tuple[int, int]], event: str) -> List[Leg]:
    """Convert a planned path into movement legs.

    The first point (the start) is skipped. If the path has only one point
    the rider is already at the target, so a zero-length leg is produced.
    The final leg carries the arrival event.

    Args:
        points: Planned path including the start point.
        event: Event name fired on reaching the final point.

    Returns:
        List of ``(x, y, event)`` legs.
    """
    pts = points[1:] if len(points) > 1 else list(points)
    legs: List[Leg] = [(px, py, None) for px, py in pts]
    px, py, _ = legs[-1]
    legs[-1] = (px, py, event)
    return legs


class Rider:
    """A delivery rider that moves on the grid and serves orders."""

    def __init__(self, rider_id: int, x: int = DEFAULT_START_X,
                 y: int = DEFAULT_START_Y, speed: int = DEFAULT_SPEED):
        """Create a rider and record its spawn event.

        Args:
            rider_id: Unique positive identifier.
            x: Initial x coordinate (default 100, a street intersection).
            y: Initial y coordinate (default 100, a street intersection).
            speed: Movement speed in units per tick (default 10).

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("rider speed must be positive")
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.special_case = False
        self.orders: List[Order] = []
        self.log: List[dict] = []
        self.completed_count = 0
        self.distance_travelled = 0
        self._legs: List[Leg] = []
        self._active_order: Optional[Order] = None
        self._planner = PathPlanner()
        self._record(EVENT_SPAWN)

    @property
    def position(self) -> Tuple[int, int]:
        """Current (x, y) position."""
        return self.x, self.y

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def is_idle(self) -> bool:
        """True if the rider has no state activity and no orders."""
        return self.state == STATE_IDLE and not self.orders

    def distance_to(self, point: Tuple[int, int]) -> int:
        """Return the Manhattan distance from the rider to ``point``."""
        return grid.manhattan(self.position, point)

    def route_points(self) -> List[Tuple[int, int]]:
        """Return the remaining planned waypoints of the rider."""
        return [(lx, ly) for lx, ly, _ in self._legs]

    def _record(self, event: str, order_id: Optional[int] = None) -> dict:
        """Append a status event to the rider log.

        Args:
            event: Event name.
            order_id: Related order identifier, if any.

        Returns:
            The created log entry.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": _current_tick(),
            "rider_id": self.rider_id,
            "state": self.state,
            "x": self.x,
            "y": self.y,
        }
        self.log.append(entry)
        return entry

    def _occupied_positions(self) -> List[Tuple[int, int]]:
        """Return positions of all other riders, used for conflict avoidance."""
        riders = get_value("riders") or []
        return [r.position for r in riders if r is not self]

    def activate_pending_order(self) -> None:
        """Start serving the first assigned order if none is active.

        Transitions the rider from idle to picking up, logs the acceptance,
        and plans the pickup and delivery routes.
        """
        if self._active_order is not None or not self.orders:
            return
        order = self.orders[0]
        self._active_order = order
        self.state = STATE_PICKING_UP
        self.special_case = False
        self._record(EVENT_ACCEPTED, order.id)
        occupied = self._occupied_positions()
        pickup = self._planner.plan(self.position, order.restaurant, occupied)
        delivery = self._planner.plan(order.restaurant, order.customer, occupied)
        self._legs = _to_legs(pickup, EVENT_ARRIVED) + _to_legs(delivery, EVENT_DELIVERED)

    def _on_leg_reached(self, event: Optional[str]) -> None:
        """Handle arrival at the end of a leg that carries an event.

        Args:
            event: Event name attached to the leg, or None.
        """
        if event is None or self._active_order is None:
            return
        order = self._active_order
        if event == EVENT_ARRIVED:
            self.state = STATE_DELIVERING
            order.mark_picked_up()
            self._record(EVENT_ARRIVED, order.id)
        elif event == EVENT_DELIVERED:
            now = _current_tick()
            order.complete(now)
            if order in self.orders:
                self.orders.remove(order)
            self._active_order = None
            self.state = STATE_IDLE
            self.special_case = False
            self.completed_count += 1
            self._record(EVENT_DELIVERED, order.id)
            self._credit_delivery_fee()

    @staticmethod
    def _credit_delivery_fee() -> None:
        """Add the delivery fee to system funds."""
        config = get_value("config") or {}
        fee = int(config.get("delivery_fee", 100))
        funds = get_value("funds") or 0
        set_value("funds", funds + fee)

    def move(self) -> None:
        """Advance the rider by one tick.

        The rider moves up to ``speed`` units along its planned route,
        following axis-aligned street segments. State transitions and log
        entries happen when waypoints tagged with events are reached.
        """
        self.activate_pending_order()
        if not self._legs:
            return
        remaining = self.speed
        while self._legs:
            target_x, target_y, event = self._legs[0]
            if self.x == target_x and self.y == target_y:
                self._legs.pop(0)
                self._on_leg_reached(event)
                continue
            if remaining <= 0:
                break
            dx = target_x - self.x
            dy = target_y - self.y
            if dx != 0:
                step = min(remaining, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(remaining, abs(dy))
                self.y += step if dy > 0 else -step
            remaining -= step
            self.distance_travelled += step
            if self._active_order is not None:
                self._active_order.distance += step
            self.special_case = self.x == target_x and self.y != target_y

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={self.state_name})")
