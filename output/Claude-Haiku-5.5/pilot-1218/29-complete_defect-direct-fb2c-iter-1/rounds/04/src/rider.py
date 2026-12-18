"""Rider model: state machine, movement and event logging.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (travelling to the restaurant)
    2 - delivering (travelling to the customer)

Transitions:
    idle -> picking up     when an order is assigned (checked in ``move``)
    picking up -> delivering when the restaurant is reached
    delivering -> idle     when the order is delivered (or the next order starts)

Every new rider registers itself in the global rider list (key ``"riders"``),
replacing any earlier rider with the same ID, so that orders can be assigned
to it by ID.
"""

import logging
from typing import Any, Dict, List, Optional, Set

from globalvar import get_value, set_value
from order_model import (
    ORDER_COMPLETED,
    ORDER_DELIVERING,
    ORDER_PICKING_UP,
    Order,
    Point,
)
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

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

HUB_POSITION = (435, 385)
DEFAULT_SPEED = 10
DEFAULT_DELIVERY_FEE = 120
MAX_STEPS_PER_TICK = 100

_planner = PathPlanner()


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position.
        speed: Movement budget in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: Assigned orders; ``orders[0]`` is the one in progress.
        special_case: True while moving straight to a target that is
            directly above/below or beside the rider.
        route: Remaining waypoints of the current leg.
        log: Chronological list of event dictionaries. Each entry contains
            at least the keys ``"event"`` and ``"order_id"``.
        distance_traveled: Total units travelled.
    """

    def __init__(
        self,
        rider_id: int,
        speed: int = DEFAULT_SPEED,
        x: int = HUB_POSITION[0],
        y: int = HUB_POSITION[1],
    ) -> None:
        """Create a rider at its starting location, register it and log spawn.

        Args:
            rider_id: Unique identifier.
            speed: Units per tick (must be positive).
            x: Initial X coordinate (default 435).
            y: Initial Y coordinate (default 385).

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed <= 0:
            raise ValueError("rider speed must be positive")
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.route: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self.distance_traveled = 0
        self._register()
        self._record(EVENT_SPAWN, None)

    def _register(self) -> None:
        """Add this rider to the global rider list, replacing same-ID riders."""
        registry = get_value("riders")
        if registry is None:
            registry = []
            set_value("riders", registry)
        registry[:] = [r for r in registry if r.rider_id != self.rider_id]
        registry.append(self)

    # ------------------------------------------------------------------
    # Properties and helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def current_order(self) -> Optional[Order]:
        """The order currently being served, or ``None``."""
        return self.orders[0] if self.orders else None

    def reset_to_idle(self) -> None:
        """Force the rider back to a clean idle state (used for recovery)."""
        self.state = STATE_IDLE
        self.route = []
        self.special_case = False

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an entry to the rider's event log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": int(get_value("tick", 0)),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %s: %s order=%s", self.rider_id, event, order_id)

    def _occupied_positions(self) -> Set[Point]:
        """Street intersections occupied by the other riders."""
        occupied: Set[Point] = set()
        for other in get_value("riders", []) or []:
            if other is not self:
                occupied.add(_planner.snap_to_street(other.position))
        return occupied

    def _set_route(self, target: Point) -> None:
        """Plan a route to ``target`` and update the special-case flag."""
        self.route = _planner.plan((self.x, self.y), target, self._occupied_positions())
        self.special_case = bool(self.route) and (
            self.x == target[0] or self.y == target[1]
        )

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _begin_pickup(self) -> None:
        """Start the pickup leg for ``orders[0]`` (idle -> picking up)."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.status = ORDER_PICKING_UP
        self._record(EVENT_ACCEPTED, order.id)
        self._set_route(order.res_center)

    def _on_arrival(self) -> bool:
        """Handle reaching the end of the current route.

        Returns:
            True if a new route was set and movement should continue,
            False if the rider has no further work this tick.
        """
        if not self.orders:
            return False
        order = self.orders[0]

        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = ORDER_DELIVERING
            order.pickup_tick = int(get_value("tick", 0))
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
            self._set_route(order.cus_center)
            return True

        if self.state == STATE_DELIVERING:
            self._record(EVENT_DELIVERED, order.id)
            self.orders.pop(0)
            order.complete()
            self._credit_delivery()
            if self.orders:
                self._begin_pickup()
                return True
            self.reset_to_idle()
            return False

        return False

    def _credit_delivery(self) -> None:
        """Add the delivery fee to system funds, if a system is running."""
        system = get_value("system")
        if system is None:
            return
        config = get_value("config", {}) or {}
        fee = int(config.get("delivery_fee", DEFAULT_DELIVERY_FEE))
        system.add_funds(fee)

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _travel(self, budget: int) -> int:
        """Consume movement budget along the current route.

        Args:
            budget: Units of movement available this tick.

        Returns:
            Remaining unused budget.
        """
        while budget > 0 and self.route:
            target_x, target_y = self.route[0]
            dx = target_x - self.x
            dy = target_y - self.y
            distance = abs(dx) + abs(dy)
            if distance <= budget:
                self.distance_traveled += distance
                self.x, self.y = target_x, target_y
                self.route.pop(0)
                budget -= distance
            else:
                step_x = min(abs(dx), budget)
                if step_x:
                    self.x += _sign(dx) * step_x
                budget -= step_x
                step_y = min(abs(dy), budget)
                if step_y:
                    self.y += _sign(dy) * step_y
                budget -= step_y
                self.distance_traveled += step_x + step_y
        return budget

    def move(self) -> None:
        """Advance the rider by one tick.

        Performs state transitions (and logs their events), moves along the
        planned route using at most ``speed`` units, and handles arrivals at
        the restaurant and the customer.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                self.reset_to_idle()
            return

        if self.state == STATE_IDLE:
            self._begin_pickup()

        budget = self.speed
        for _ in range(MAX_STEPS_PER_TICK):
            if self.route:
                budget = self._travel(budget)
                if self.route:
                    break  # budget exhausted mid-route
            if not self._on_arrival():
                break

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
            "distance_traveled": self.distance_traveled,
        }

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
            f"state={self.state_name}, orders={len(self.orders)})"
        )
