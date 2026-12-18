"""Rider model: state machine, movement along planned routes and event logging.

Rider states:
    0 = idle, 1 = picking up (en route to restaurant),
    2 = delivering (en route to customer).

Each call to :meth:`Rider.move` advances the rider by one tick. State
transitions and their log entries happen inside ``move``.
"""

import logging
from typing import TYPE_CHECKING, Any, Dict, List, Optional, Tuple

from config import DEFAULT_CONFIG
from globalvar import get_value, set_value
from path_planner import PathPlanner, Point, to_grid_center, validate_coordinate

if TYPE_CHECKING:  # pragma: no cover - only for type hints
    from order_model import Order

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Default spawn point: the center of grid cell (0, 0).
DEFAULT_START_X = 50
DEFAULT_START_Y = 50


def _current_tick() -> int:
    """Return the current simulated tick from global storage."""
    return int(get_value("current_tick", 0) or 0)


def _config() -> Dict[str, Any]:
    """Return the active configuration, falling back to defaults."""
    return get_value("config") or dict(DEFAULT_CONFIG)


class Rider:
    """A delivery rider that serves a queue of orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units (grid cell centers).
        speed: Movement speed in units per tick.
        state: Current state enum (0 idle, 1 picking up, 2 delivering).
        orders: Assigned orders; ``orders[0]`` is the one being served.
        special_case: True while moving straight to a target directly
            above/below/beside the rider.
        route: Remaining waypoints of the current leg.
        log: Chronological list of event dictionaries. Each entry has the keys
            ``event`` and ``order_id`` plus ``time``, ``x``, ``y`` and ``state``.
    """

    def __init__(
        self,
        rider_id: int,
        speed: Optional[int] = None,
        x: Optional[int] = None,
        y: Optional[int] = None,
    ) -> None:
        """Create a rider in the idle state and log its ``spawn`` event.

        Explicit ``x``/``y`` values are validated (0-800) and converted to the
        center of their grid cell. Without them the rider spawns at the center
        of the default cell.

        Args:
            rider_id: Unique rider identifier.
            speed: Optional speed override; defaults to the configured speed.
            x: Optional initial x position (0-800).
            y: Optional initial y position (0-800).

        Raises:
            ValueError: If the speed is not positive or a position is invalid.
        """
        if speed is None:
            speed = int(_config().get("rider_speed", DEFAULT_CONFIG["rider_speed"]))
        if speed <= 0:
            raise ValueError("rider speed must be positive")

        if x is None and y is None:
            start_x, start_y = DEFAULT_START_X, DEFAULT_START_Y
        else:
            raw_x = validate_coordinate(DEFAULT_START_X if x is None else x, "x")
            raw_y = validate_coordinate(DEFAULT_START_Y if y is None else y, "y")
            start_x, start_y = to_grid_center(raw_x, raw_y)

        self.rider_id = rider_id
        self.x = start_x
        self.y = start_y
        self.speed = speed
        self.state = STATE_IDLE
        self.orders: List["Order"] = []
        self.special_case = False
        self.route: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._record("spawn", None)
        logger.info("Rider #%d spawned at (%d, %d)", rider_id, start_x, start_y)

    # ------------------------------------------------------------------ logging
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change record to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider #%d %s order=%s at (%d,%d)", self.rider_id, event, order_id, self.x, self.y)

    # ------------------------------------------------------------- state logic
    def _reset_to_idle(self) -> None:
        """Return the rider to the idle state and clear the current route."""
        self.state = STATE_IDLE
        self.route = []
        self.special_case = False

    def _plan_to(self, target: Tuple[int, int]) -> None:
        """Compute the route from the current position to ``target``."""
        route = self._planner.plan((self.x, self.y), target, self.speed)
        self.route = list(route.waypoints)
        self.special_case = route.special_case

    def _start_pickup(self, order: "Order") -> None:
        """Transition Idle -> Picking Up when an order is accepted."""
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._record("accepted_order", order.id)
        self._plan_to(order.restaurant)

    def _arrive_at_merchant(self, order: "Order") -> None:
        """Handle arrival at the restaurant and start the delivery leg."""
        self.state = STATE_DELIVERING
        order.status = "delivering"
        self._record("arrived_at_merchant", order.id)
        self._plan_to(order.customer)

    def _deliver(self, order: "Order") -> None:
        """Complete the order, credit the fee and return to idle."""
        order.complete(_current_tick())
        fee = int(_config().get("delivery_fee", DEFAULT_CONFIG["delivery_fee"]))
        set_value("funds", int(get_value("funds", 0) or 0) + fee)
        self._record("delivered_to_customer", order.id)
        if order in self.orders:
            self.orders.remove(order)
        self._reset_to_idle()
        logger.info("Rider #%d delivered order #%s", self.rider_id, order.id)

    def _travel(self, budget: int) -> Tuple[int, bool]:
        """Move along the current route using at most ``budget`` units.

        Movement is axis-aligned: each waypoint is reached by moving along one
        street direction at a time, which produces right-angle turns.

        Returns:
            A tuple ``(remaining_budget, arrived)`` where ``arrived`` is True
            when the route has been fully consumed.
        """
        while budget > 0 and self.route:
            target_x, target_y = self.route[0]
            dx = target_x - self.x
            dy = target_y - self.y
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
            if (self.x, self.y) == (target_x, target_y):
                self.route.pop(0)
        return budget, not self.route

    # ---------------------------------------------------------------- public
    def move(self) -> None:
        """Advance the rider by one tick.

        Performs the state transitions:
            * Idle -> Picking Up when an order is present (``accepted_order``).
            * Picking Up -> Delivering on reaching the restaurant
              (``arrived_at_merchant``).
            * Delivering -> Idle on reaching the customer
              (``delivered_to_customer``).
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                self._reset_to_idle()
            return

        order = self.orders[0]
        budget = self.speed

        if self.state == STATE_IDLE:
            self._start_pickup(order)

        if self.state == STATE_PICKING_UP:
            budget, arrived = self._travel(budget)
            if not arrived:
                return
            self._arrive_at_merchant(order)

        if self.state == STATE_DELIVERING:
            _, arrived = self._travel(budget)
            if arrived:
                self._deliver(order)

    def recover(self) -> None:
        """Restore a consistent state after an unexpected error.

        The rider keeps its queued orders but drops the current route and
        returns to idle so the next tick restarts the leg cleanly.
        """
        logger.warning("Recovering rider #%d to idle state", self.rider_id)
        self._reset_to_idle()

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": list(self.log),
        }
