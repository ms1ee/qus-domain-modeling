"""Rider entity: state, order list, movement and event logging."""

from __future__ import annotations

import logging
from typing import Any, Dict, List, Optional, Tuple

from config import Config
from globalvar import get_value
from order_model import ORDER_ASSIGNED, ORDER_COMPLETED, Order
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

_PLANNER = PathPlanner()


def _config() -> Config:
    """Return the active configuration or the defaults."""
    cfg = get_value("config")
    return cfg if isinstance(cfg, Config) else Config()


def _current_tick() -> int:
    """Return the current simulation tick."""
    return int(get_value("current_tick", 0))


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: All assigned orders, including completed ones (history).
        special_case: True when the rider is directly above or below its
            current target (straight-line movement).
        log: Status change records; each entry is a dict with at least the
            keys ``event`` and ``order_id``.
    """

    def __init__(self, rider_id: int, x: Optional[int] = None,
                 y: Optional[int] = None, speed: Optional[int] = None) -> None:
        """Create a rider idle at the spawn point.

        Args:
            rider_id: Unique identifier.
            x: Optional starting X; defaults to the configured spawn point.
            y: Optional starting Y; defaults to the configured spawn point.
            speed: Optional speed; defaults to the configured rider speed.
        """
        cfg = _config()
        self.rider_id = rider_id
        self.x = cfg.spawn_x if x is None else x
        self.y = cfg.spawn_y if y is None else y
        self.speed = cfg.rider_speed if speed is None else speed
        self.state = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._path: List[Tuple[int, int]] = []
        self._path_goal: Optional[Tuple[int, int]] = None
        self.log_event("spawn", None)

    @property
    def position(self) -> Tuple[int, int]:
        """Current position as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    def log_event(self, event: str, order_id: Optional[int]) -> Dict[str, Any]:
        """Append a status record to the rider's log.

        Args:
            event: Event name such as ``spawn`` or ``accepted_order``.
            order_id: Related order identifier, or None.

        Returns:
            The appended log entry.
        """
        entry = {
            "tick": _current_tick(),
            "event": event,
            "rider_id": self.rider_id,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)
        return entry

    def current_order(self) -> Optional[Order]:
        """Return the order being served now (first not completed), or None."""
        for order in self.orders:
            if order.status != ORDER_COMPLETED:
                return order
        return None

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != ORDER_COMPLETED]

    def completed_orders(self) -> List[Order]:
        """Return delivered orders (delivery history)."""
        return [o for o in self.orders if o.status == ORDER_COMPLETED]

    def sync_state(self) -> None:
        """Derive the rider state from its current order.

        Keeps the state consistent with the order list: idle without active
        orders, picking up while the current order is assigned, and
        delivering once the order has been picked up.
        """
        order = self.current_order()
        if order is None:
            self.state = STATE_IDLE
            self.special_case = False
            self._clear_path()
            return
        new_state = (STATE_PICKING_UP if order.status == ORDER_ASSIGNED
                     else STATE_DELIVERING)
        if new_state != self.state:
            self._clear_path()
        self.state = new_state

    def move(self) -> None:
        """Advance the rider by one tick.

        Moves towards the restaurant while picking up and towards the
        customer while delivering. Arrival triggers the state transitions
        and log entries ``arrived_at_merchant`` and
        ``delivered_to_customer``.
        """
        self.sync_state()
        order = self.current_order()
        if order is None:
            return
        if self.state == STATE_PICKING_UP:
            target = order.restaurant_pos
        else:
            target = order.customer_pos
        self._travel_towards(target)
        if self.position == target:
            self._on_arrival(order)
            self.sync_state()

    def _on_arrival(self, order: Order) -> None:
        """Handle reaching the restaurant or the customer."""
        tick = _current_tick()
        self._clear_path()
        if order.status == ORDER_ASSIGNED:
            order.mark_picked_up(tick)
            self.log_event("arrived_at_merchant", order.id)
        else:
            order.complete(tick)
            self.log_event("delivered_to_customer", order.id)

    def _clear_path(self) -> None:
        """Forget the cached route."""
        self._path = []
        self._path_goal = None

    def _plan(self, target: Tuple[int, int]) -> None:
        """Compute and cache the street route to ``target``."""
        waypoints = _PLANNER.plan(self.position, target)
        self._path = [c.as_tuple() for c in waypoints]
        self._path_goal = target
        self.special_case = self.x == target[0] or self.y == target[1]

    def _travel_towards(self, target: Tuple[int, int]) -> None:
        """Spend up to ``speed`` units of movement along the street route."""
        if self.position == target:
            return
        if self._path_goal != target or not self._path:
            self._plan(target)
        budget = int(self.speed)
        while budget > 0 and self._path:
            nx, ny = self._path[0]
            dist = abs(nx - self.x) + abs(ny - self.y)
            if dist <= budget:
                self.x, self.y = nx, ny
                self._path.pop(0)
                budget -= dist
            else:
                if nx != self.x:
                    step = min(budget, abs(nx - self.x))
                    self.x += step if nx > self.x else -step
                else:
                    step = min(budget, abs(ny - self.y))
                    self.y += step if ny > self.y else -step
                budget = 0
        if self.position == target:
            self._clear_path()
