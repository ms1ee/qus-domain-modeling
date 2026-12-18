"""Rider model: movement along grid streets, state transitions and event logs.

Rider states:
    0 - idle: no order in hand.
    1 - picking up: travelling to the restaurant of the current order.
    2 - delivering: travelling to the customer of the current order.

Orders are assigned by appending them to ``rider.orders``. The first entry is
the order being served. ``move()`` advances the rider by ``speed`` units per
call (one tick) and performs every state transition that is reached.

Logged events (``rider.log``) are dictionaries with at least the keys
``"event"`` and ``"order_id"``:
    "spawn", "accepted_order", "arrived_at_merchant", "delivered_to_customer".
"""

import logging

import globalvar
import grid
from path_planner import PathPlanner

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

DEFAULT_SPEED = 10
SPAWN_POINT = (50, 50)  # centre of grid cell (0, 0)

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

logger = logging.getLogger(__name__)


def _current_tick() -> int:
    """Return the current simulation tick stored in the global variables."""
    return int(globalvar.get_value("tick", 0))


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (integers, 0-800).
        speed: Movement in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True when the current leg is a straight line
            (target directly above/below or beside the rider).
        path: Remaining waypoints for the current leg.
        route_history: Every waypoint the rider has reached, in order.
        log: Chronological list of status-change records.
    """

    def __init__(self, rider_id: int, speed: int = DEFAULT_SPEED) -> None:
        """Create a rider at the spawn point in the idle state.

        Args:
            rider_id: Positive unique identifier.
            speed: Positive movement speed in units per tick.

        Raises:
            ValueError: If ``rider_id`` or ``speed`` is invalid.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) or rider_id <= 0:
            raise ValueError("rider_id must be a positive integer")
        if isinstance(speed, bool) or not isinstance(speed, int) or speed <= 0:
            raise ValueError("speed must be a positive integer (units per tick)")

        self.rider_id = rider_id
        self.x, self.y = SPAWN_POINT
        self.speed = speed
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.route_history = [(self.x, self.y)]
        self.log = []
        self._record(EVENT_SPAWN, None)

    @property
    def position(self):
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def is_idle(self) -> bool:
        """True when the rider is idle and holds no orders."""
        return self.state == IDLE and not self.orders

    def move(self) -> None:
        """Advance the rider by one tick.

        * Idle riders with an assigned order accept it (idle -> picking up).
        * Busy riders travel up to ``speed`` units along their route.
        * On reaching the restaurant the rider switches to delivering; on
          reaching the customer the order completes and the rider either
          accepts the next queued order or becomes idle.
        """
        if self.state == IDLE:
            if self.orders:
                self._accept_order(self.orders[0])
            return

        self._travel()
        if not self.path:
            self._handle_arrival()

    def reset_to_idle(self) -> None:
        """Repair helper: clear the route and return the rider to idle."""
        self.state = IDLE
        self.path = []
        self.special_case = False

    def to_dict(self) -> dict:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
        }

    def _record(self, event: str, order_id) -> None:
        """Append a status-change entry to the rider log."""
        self.log.append(
            {
                "tick": _current_tick(),
                "event": event,
                "order_id": order_id,
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def _accept_order(self, order) -> None:
        """Start the pickup leg for ``order``: idle/picking transition."""
        self.state = PICKING_UP
        self._plan_to(order.restaurant)
        self._record(EVENT_ACCEPTED, order.id)
        logger.info("Rider %d accepted order %d", self.rider_id, order.id)

    def _handle_arrival(self) -> None:
        """Process reaching the end of the current leg."""
        if not self.orders:
            self.reset_to_idle()
            return

        order = self.orders[0]
        if self.state == PICKING_UP:
            self._record(EVENT_ARRIVED, order.id)
            self.state = DELIVERING
            self._plan_to(order.customer)
        elif self.state == DELIVERING:
            finished = self.orders.pop(0)
            finished.complete(_current_tick())
            self._record(EVENT_DELIVERED, finished.id)
            if self.orders:
                self._accept_order(self.orders[0])
            else:
                self.reset_to_idle()

    def _travel(self) -> None:
        """Move along the remaining waypoints using at most ``speed`` units.

        Movement is axis-aligned: the rider first closes any horizontal gap,
        then any vertical gap, to reach the next waypoint.
        """
        budget = self.speed
        while budget > 0 and self.path:
            target_x, target_y = self.path[0]
            d_x = target_x - self.x
            d_y = target_y - self.y
            if d_x != 0:
                step = min(abs(d_x), budget)
                self.x += step if d_x > 0 else -step
                budget -= step
            elif d_y != 0:
                step = min(abs(d_y), budget)
                self.y += step if d_y > 0 else -step
                budget -= step

            if (self.x, self.y) == (target_x, target_y):
                self.path.pop(0)
                self.route_history.append((target_x, target_y))

    def _plan_to(self, target) -> None:
        """Compute the route from the current position to ``target``.

        If the rider is not on a cell centre, its first leg moves to the
        centre of its current cell so that routes are always planned on the
        grid.
        """
        start = (self.x, self.y)
        start_cell_point = grid.cell_to_point(grid.point_to_cell(start))
        self.special_case = PathPlanner.classify(start_cell_point, target) in (
            "vertical",
            "horizontal",
        )
        route = []
        if start_cell_point != start:
            route.append(start_cell_point)
        route.extend(PathPlanner().plan(start_cell_point, target))
        self.path = route
