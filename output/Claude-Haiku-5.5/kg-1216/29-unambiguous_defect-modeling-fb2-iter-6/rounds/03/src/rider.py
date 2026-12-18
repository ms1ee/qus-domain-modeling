"""Rider model: state machine, movement and event logging.

State transitions:
    IDLE (0) -> PICKING_UP (1) when an order is accepted,
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant,
    DELIVERING (2) -> IDLE (0) (or PICKING_UP for the next order) on delivery.

Conflict handling: riders never block each other, so no deadlock can occur.
Each rider always makes progress along its own route, and two riders may share
a point, which is reported by the display but does not stall the simulation.
"""

import logging
from typing import Any, Dict, List, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking_up",
    STATE_DELIVERING: "delivering",
}

# Deterministic initial conditions. The spawn point lies in the interior of the
# map on a street (y = 100) and is not an integer-hundred location point.
DEFAULT_SPAWN_POINT = (150, 100)
DEFAULT_RIDER_SPEED = 10

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves along streets and serves orders in sequence.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current integer coordinates.
        speed: Movement budget per tick, in map units.
        state: One of STATE_IDLE, STATE_PICKING_UP, STATE_DELIVERING.
        orders: Assigned orders, served in list order.
        special_case: True while the rider is off the street network.
        path: Remaining route points.
        log: Chronological event records (dicts with "event" and "order_id").
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider at the default street spawn point.

        Args:
            rider_id: Unique positive identifier.

        Raises:
            ValueError: If ``rider_id`` is not a positive integer.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) or rider_id <= 0:
            raise ValueError("rider_id must be a positive integer")
        self.rider_id = rider_id
        self.x, self.y = DEFAULT_SPAWN_POINT
        self.speed = DEFAULT_RIDER_SPEED
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.path: List[Tuple[int, int]] = []
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def position(self) -> Tuple[int, int]:
        """Current position as ``(x, y)``."""
        return self.x, self.y

    def is_idle(self) -> bool:
        """Return True when the rider has no work and is available."""
        return self.state == STATE_IDLE and not self.orders

    @staticmethod
    def _tick() -> int:
        """Return the current simulation tick."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    def _record(self, event: str, order_id: Any) -> None:
        """Append an event entry to the rider log."""
        entry = {
            "tick": self._tick(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)

    def _plan(self, goal: Tuple[int, int]) -> None:
        """Compute a route from the current position to ``goal``."""
        try:
            self.path = list(_PLANNER.plan(self.position, goal))
        except ValueError as exc:
            logger.error("Rider %d route failure: %s; relocating to target",
                         self.rider_id, exc)
            self.x, self.y = goal
            self.path = []

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _start_pickup(self, tick: int) -> None:
        """Begin serving the first assigned order by heading to its restaurant."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.set_status("picking_up")
        self._record("accepted_order", order.id)
        self._plan(order.restaurant)
        logger.info("Rider %d accepted order %d at tick %d", self.rider_id, order.id, tick)

    def _arrive_merchant(self, order: Any) -> None:
        """Handle arrival at the restaurant and head for the customer."""
        self.state = STATE_DELIVERING
        order.set_status("delivering")
        self._record("arrived_at_merchant", order.id)
        self._plan(order.customer)

    def _deliver(self, order: Any, tick: int) -> None:
        """Complete the current order and move on to the next one if any."""
        order.complete(tick)
        self._record("delivered_to_customer", order.id)
        self.orders.pop(0)
        if self.orders:
            self._start_pickup(tick)
        else:
            self.state = STATE_IDLE
            self.path = []

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _travel(self, order: Any) -> None:
        """Advance along the path by up to ``speed`` units."""
        budget = self.speed
        moved = 0
        while budget > 0 and self.path:
            nx, ny = self.path[0]
            dx = nx - self.x
            dy = ny - self.y
            distance = abs(dx) + abs(dy)
            if distance == 0:
                self.path.pop(0)
                continue
            if distance <= budget:
                self.x, self.y = nx, ny
                self.path.pop(0)
                budget -= distance
                moved += distance
            else:
                # Path segments are axis-aligned, so only one component is non-zero.
                if dx:
                    self.x += (1 if dx > 0 else -1) * budget
                else:
                    self.y += (1 if dy > 0 else -1) * budget
                moved += budget
                budget = 0
        if moved:
            order.add_distance(moved)
        self.special_case = not _PLANNER.is_on_road(self.position)

    def move(self) -> None:
        """Advance the rider by one tick, applying any state transitions."""
        tick = self._tick()
        if self.state == STATE_IDLE and self.orders:
            self._start_pickup(tick)
        if not self.orders:
            self.state = STATE_IDLE
            self.path = []
            self.special_case = False
            return

        order = self.orders[0]
        self._travel(order)

        if self.state == STATE_PICKING_UP and not self.path \
                and self.position == order.restaurant:
            self._arrive_merchant(order)
        if self.state == STATE_DELIVERING and not self.path \
                and self.position == order.customer:
            self._deliver(order, tick)

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES[self.state],
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
        }
