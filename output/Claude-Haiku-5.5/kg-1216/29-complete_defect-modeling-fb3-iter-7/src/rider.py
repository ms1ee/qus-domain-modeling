"""Rider model: state machine, movement and per-rider event log.

Rider states:
    0 = idle, 1 = picking up (en route to restaurant),
    2 = delivering (en route to customer).

Assigning an order means appending it to ``rider.orders``. The next call to
``move()`` performs the idle -> picking-up transition and logs
``accepted_order``; arrivals and deliveries are logged inside ``move()`` too.
"""

import logging
from typing import Any, Dict, List, Tuple

from globalvar import get_value
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

DEFAULT_RIDER_SPEED = 10
# Initial position: centre of grid cell (0, 0), using center = (x // 100) * 100 + 50.
SPAWN_POSITION = (50, 50)
MAX_LOG_ENTRIES = 10000


class Position(tuple):
    """An (x, y) tuple that can also be called, for backward compatibility.

    ``rider.position`` yields a ``Position`` that compares equal to a plain
    ``(x, y)`` tuple, and ``rider.position()`` still returns a plain tuple.
    """

    def __call__(self) -> Tuple[int, int]:
        """Return the coordinates as a plain tuple."""
        return (self[0], self[1])


def _toward(delta: int, amount: int) -> int:
    """Return ``amount`` with the sign of ``delta``."""
    return amount if delta > 0 else -amount


class Rider:
    """A delivery rider that moves along streets and carries orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Distance covered per tick.
        state: Current status enum (0-2).
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while following a straight-line (aligned) route.
        route: Remaining waypoints of the current leg.
        log: Status-change records (dicts with "event" and "order_id" keys).
    """

    def __init__(self, rider_id: int) -> None:
        """Create a new idle rider at the centre of the first grid cell.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        config = get_value("config") or {}
        self.rider_id: int = int(rider_id)
        self.x, self.y = SPAWN_POSITION
        self.speed: int = int(config.get("default_rider_speed", DEFAULT_RIDER_SPEED))
        self.state: int = IDLE
        self.orders: List[Order] = []
        self.special_case: bool = False
        self.route: List[Tuple[int, int]] = []
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Position:
        """Current (x, y) position as a callable tuple."""
        return Position((self.x, self.y))

    def state_name(self) -> str:
        """Return a human readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    @staticmethod
    def _now() -> int:
        """Return the current simulated time from the global store."""
        return int(get_value("simulated_time", 0) or 0)

    def _record(self, event: str, order_id: Any) -> None:
        """Append a status-change record to the rider log."""
        entry = {
            "time": self._now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]
        logger.debug("rider %s %s order=%s", self.rider_id, event, order_id)

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the idle -> picking-up transition for new orders, movement
        along the planned route, arrival at the restaurant (picking up ->
        delivering) and delivery to the customer (delivering -> next order or
        idle).
        """
        if self.state == IDLE:
            if not self.orders:
                return
            self._begin_leg(self.orders[0])

        if not self.orders:
            self._become_idle()
            return

        order = self.orders[0]
        target = order.res_pos if self.state == PICKING_UP else order.cus_pos
        self._step(target)

        if self.state == PICKING_UP and (self.x, self.y) == tuple(order.res_pos):
            self._arrive_at_merchant(order)
        elif self.state == DELIVERING and (self.x, self.y) == tuple(order.cus_pos):
            self._deliver(order)

    def _begin_leg(self, order: Order) -> None:
        """Start the pickup leg for ``order``."""
        self.state = PICKING_UP
        order.status = "picking_up"
        self._plan_to(order.res_pos)
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self, order: Order) -> None:
        """Handle arrival at the restaurant."""
        self.state = DELIVERING
        order.status = "delivering"
        self._record("arrived_at_merchant", order.id)
        self._plan_to(order.cus_pos)

    def _deliver(self, order: Order) -> None:
        """Handle delivery to the customer and release the order."""
        order.complete(self._now())
        self._record("delivered_to_customer", order.id)
        self.orders.pop(0)
        self.route = []
        self.special_case = False
        system = get_value("system")
        if system is not None:
            system.on_order_completed(order)
        if self.orders:
            self._begin_leg(self.orders[0])
        else:
            self._become_idle()

    def _become_idle(self) -> None:
        """Return the rider to the idle state."""
        self.state = IDLE
        self.route = []
        self.special_case = False

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _plan_to(self, target: Tuple[int, int]) -> None:
        """Compute a fresh route from the current position to ``target``."""
        target = (int(target[0]), int(target[1]))
        route = self._planner.plan((self.x, self.y), target, self.speed)
        self.route = list(route.waypoints)
        self.special_case = (self.x, self.y) != target and (
            self.x == target[0] or self.y == target[1]
        )

    def _step(self, target: Tuple[int, int]) -> None:
        """Move up to ``speed`` units along the current route."""
        target = (int(target[0]), int(target[1]))
        if not self.route and (self.x, self.y) != target:
            self._plan_to(target)
        budget = self.speed
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            dx = tx - self.x
            dy = ty - self.y
            distance = abs(dx) + abs(dy)
            if distance == 0:
                self.route.pop(0)
                continue
            if distance <= budget:
                self.x, self.y = tx, ty
                self.route.pop(0)
                budget -= distance
            else:
                move_x = _toward(dx, min(abs(dx), budget)) if dx else 0
                self.x += move_x
                budget -= abs(move_x)
                if budget > 0 and dy:
                    self.y += _toward(dy, min(abs(dy), budget))
                budget = 0

    # ------------------------------------------------------------------
    # Serialisation
    # ------------------------------------------------------------------
    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
        }

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
            f"state={self.state_name()}, orders={len(self.orders)})"
        )
