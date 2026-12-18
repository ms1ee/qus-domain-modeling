"""Rider entity: state machine, movement along streets, and event log.

Rider states:
    0 (IDLE)        - available, no active order
    1 (PICKING_UP)  - driving to the restaurant of the current order
    2 (DELIVERING)  - driving to the customer of the current order

Events recorded in ``Rider.log``:
    spawn, accepted_order, arrived_at_merchant, delivered_to_customer
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import config
import globalvar
from path_planner import PathPlanner, Point

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES: Dict[int, str] = {IDLE: "Idle", PICKING_UP: "Picking up", DELIVERING: "Delivering"}

_MAX_STAGE_STEPS = 4
_default_planner: Optional[PathPlanner] = None


def _shared_planner() -> PathPlanner:
    """Return a lazily created planner shared by all riders."""
    global _default_planner
    if _default_planner is None:
        _default_planner = PathPlanner()
    return _default_planner


def _current_tick() -> int:
    """Return the current simulation tick."""
    return int(globalvar.get_value("tick", 0))


def _adjust_funds(delta: int) -> None:
    """Add ``delta`` (may be negative) to the system funds."""
    globalvar.set_value("funds", int(globalvar.get_value("funds", 0)) + delta)


class Rider:
    """A delivery rider that moves along streets and serves orders in sequence.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate (0-800).
        y: Current y coordinate (0-800).
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; index 0 is the order being served.
        special_case: True while the rider is in the middle of a street segment.
        route: Remaining waypoints to the current target.
        target: Current destination (restaurant or customer) or None.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int, planner: Optional[PathPlanner] = None) -> None:
        """Create a rider at a road intersection and log its spawn event.

        Args:
            rider_id: Unique rider identifier (1-based).
            planner: Optional path planner; a shared instance is used by default.
        """
        self.rider_id: int = rider_id
        self._planner: PathPlanner = planner or _shared_planner()
        self.x, self.y = self._planner.spawn_point(rider_id)
        self.speed: int = int(config.setting("base_speed")) + (
            (rider_id - 1) % 3
        ) * int(config.setting("speed_step"))
        self.state: int = IDLE
        self.orders: list = []
        self.special_case: bool = False
        self.route: List[Point] = []
        self.target: Optional[Point] = None
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    @property
    def position(self) -> Tuple[int, int]:
        """Current position as an (x, y) tuple."""
        return self.x, self.y

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append an entry to the rider's event log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)

    def accept_pending(self) -> bool:
        """Start serving the first assigned order if the rider is idle.

        Returns:
            True when a new pickup leg was started.
        """
        if self.state != IDLE or not self.orders:
            return False
        order = self.orders[0]
        self.state = PICKING_UP
        self.target = order.res_pos
        order.status = "picking_up"
        self.route = self._planner.plan_route((self.x, self.y), self.target)
        self.special_case = not self._planner.is_intersection(self.x, self.y)
        self._record("accepted_order", order.id)
        return True

    def move(self) -> None:
        """Advance the rider by one tick.

        Performs any pending idle->picking-up transition, moves up to ``speed``
        units along the planned route, and triggers arrival transitions when
        the rider reaches the restaurant or the customer.
        """
        tick = _current_tick()
        if self.state == IDLE:
            if not self.orders:
                return
            self.accept_pending()
        budget = self.speed
        for _ in range(_MAX_STAGE_STEPS):
            if self.state == IDLE:
                break
            if self.route:
                budget = self._travel(budget)
                if self.route:
                    break
            self._arrive(tick)

    def _travel(self, budget: int) -> int:
        """Move along the current route using at most ``budget`` units.

        Movement is axis-aligned: the rider moves along the street towards the
        next waypoint, so it never cuts through blocks.

        Returns:
            The unused part of the movement budget.
        """
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx == 0 and dy == 0:
                self.route.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            if (self.x, self.y) == (tx, ty):
                self.route.pop(0)
        self.special_case = not self._planner.is_intersection(self.x, self.y)
        return budget

    def _arrive(self, tick: int) -> None:
        """Handle reaching the current target (restaurant or customer)."""
        if not self.orders:
            self.state = IDLE
            self.target = None
            self.route = []
            return
        order = self.orders[0]
        if self.state == PICKING_UP:
            self.state = DELIVERING
            self.target = order.cus_pos
            order.status = "delivering"
            self.route = self._planner.plan_route((self.x, self.y), self.target)
            self._record("arrived_at_merchant", order.id)
        elif self.state == DELIVERING:
            order.complete(tick)
            self.orders.pop(0)
            self._record("delivered_to_customer", order.id)
            fee = int(config.setting("delivery_fee"))
            cost = int(config.setting("operational_cost"))
            _adjust_funds(fee - cost)
            self.state = IDLE
            self.target = None
            self.route = []
            self.special_case = False
            self.accept_pending()

    def ensure_consistency(self) -> None:
        """Repair the rider's state after an unexpected error.

        Ensures that an idle rider with orders starts its pickup, a busy rider
        without orders becomes idle, and a busy rider always has a target.
        """
        if self.state != IDLE and not self.orders:
            self.state = IDLE
            self.target = None
            self.route = []
            self.special_case = False
            logger.warning("Rider %d reset to idle (no orders).", self.rider_id)
        if self.state == IDLE:
            self.accept_pending()
        elif self.target is None and self.orders:
            order = self.orders[0]
            self.target = order.res_pos if self.state == PICKING_UP else order.cus_pos
            self.route = self._planner.plan_route((self.x, self.y), self.target)
            logger.warning("Rider %d target restored.", self.rider_id)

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
            "log": list(self.log),
        }
