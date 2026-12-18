"""Rider model: movement, state transitions and event logging.

Rider states:
    0 - idle: available for new orders.
    1 - picking up: travelling to the restaurant of the current order.
    2 - delivering: travelling to the customer of the current order.

Each call to :meth:`Rider.move` advances the rider by one tick. State
transitions and their log entries happen inside :meth:`Rider.move`.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import config
from globalvar import get_value, set_value
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Initial rider attributes as specified by the product owner.
SPAWN_POSITION = (435, 385)
SPAWN_SPEED = 10

Point = Tuple[int, int]


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Distance covered per tick (units/tick).
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: Assigned orders; the first element is the active order.
        special_case: True while the rider is held back by a conflict.
        route: Remaining waypoints for the current leg.
        wait_ticks: Consecutive ticks spent waiting on a blocked waypoint.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the fixed spawn location, idle with speed 10.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = SPAWN_POSITION
        self.speed = SPAWN_SPEED
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.route: List[Point] = []
        self.wait_ticks = 0
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Accessors
    # ------------------------------------------------------------------ #
    @property
    def position(self) -> Point:
        """Current position as an (x, y) tuple."""
        return (self.x, self.y)

    @property
    def load(self) -> int:
        """Number of orders currently assigned to this rider."""
        return len(self.orders)

    def is_idle(self) -> bool:
        """Return True if the rider is available for new work."""
        return self.state == IDLE

    def current_target(self) -> Optional[Point]:
        """Return the destination for the current state.

        Returns:
            Restaurant position while picking up, customer position while
            delivering, or None if the rider has no orders.
        """
        if not self.orders:
            return None
        order = self.orders[0]
        if self.state == PICKING_UP:
            return (int(order.res_pos[0]), int(order.res_pos[1]))
        return (int(order.cus_pos[0]), int(order.cus_pos[1]))

    # ------------------------------------------------------------------ #
    # Simulation
    # ------------------------------------------------------------------ #
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles idle-to-picking-up transitions when an order is assigned,
        movement along the planned route, and arrival events at the
        restaurant and the customer.
        """
        if not self.orders:
            if self.state != IDLE:
                logger.warning("Rider %s had state %s without orders; resetting to idle",
                               self.rider_id, self.state)
                self.state = IDLE
            self.route = []
            self.special_case = False
            return

        if self.state == IDLE:
            self.state = PICKING_UP
            self.route = []
            self.wait_ticks = 0
            self.orders[0].status = "picking_up"
            self._record("accepted_order", self.orders[0].id)

        target = self.current_target()
        if target is None:
            return
        if self.position == target:
            self._arrive()
            return

        if not self.route:
            self.route = PathPlanner.plan(self.position, target)
        self._advance()

        if self.position == target:
            self._arrive()

    def _advance(self) -> None:
        """Spend this tick's movement budget along the planned route."""
        remaining = self.speed
        self.special_case = False
        while remaining > 0 and self.route:
            wx, wy = self.route[0]
            if self._is_blocked((wx, wy)) and self.wait_ticks < config.MAX_BLOCK_WAIT:
                # Yield to the moving rider occupying the waypoint (conflict avoidance).
                self.wait_ticks += 1
                self.special_case = True
                return
            self.wait_ticks = 0

            dx = wx - self.x
            dy = wy - self.y
            if dx != 0:
                step = min(remaining, abs(dx))
                self.x += step if dx > 0 else -step
            elif dy != 0:
                step = min(remaining, abs(dy))
                self.y += step if dy > 0 else -step
            else:
                self.route.pop(0)
                continue

            remaining -= step
            if (self.x, self.y) == (wx, wy):
                self.route.pop(0)

    def _is_blocked(self, point: Point) -> bool:
        """Return True if another moving rider (with orders) occupies ``point``.

        Idle riders parked at a location do not obstruct traffic.
        """
        for other in get_value("riders") or []:
            if other is self or not other.orders:
                continue
            if other.position == point:
                return True
        return False

    def _arrive(self) -> None:
        """Handle arrival at the current target (restaurant or customer)."""
        if not self.orders:
            return
        order = self.orders[0]

        if self.state == PICKING_UP:
            self.state = DELIVERING
            self.route = []
            self.wait_ticks = 0
            order.status = "delivering"
            self._record("arrived_at_merchant", order.id)
            return

        if self.state == DELIVERING:
            self.orders.pop(0)
            tick = int(get_value("tick") or 0)
            order.complete(tick)
            set_value("funds", int(get_value("funds") or 0) + config.DELIVERY_FEE)
            self._record("delivered_to_customer", order.id)
            self.route = []
            self.wait_ticks = 0
            if self.orders:
                self.state = PICKING_UP
                self.orders[0].status = "picking_up"
                self._record("accepted_order", self.orders[0].id)
            else:
                self.state = IDLE
                self.special_case = False

    # ------------------------------------------------------------------ #
    # Logging and serialisation
    # ------------------------------------------------------------------ #
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        entry = {
            "tick": int(get_value("tick") or 0),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s (order %s)", self.rider_id, event, order_id)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "log": list(self.log),
        }
