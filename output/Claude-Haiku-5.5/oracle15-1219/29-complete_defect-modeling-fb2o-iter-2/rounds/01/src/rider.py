"""Rider model: state machine, movement along streets and event logging."""

import logging

from config import active_config
from globalvar import get_value
from order_model import STATUS_DELIVERING, STATUS_PICKING_UP
from path_planner import GridMap, PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Default spawn point: the centre of grid cell (0, 0).
DEFAULT_SPAWN_X, DEFAULT_SPAWN_Y = GridMap().cell_center(0, 0)


def _now():
    """Return the current simulated time from the global store."""
    return get_value("simulated_time", 0)


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id (int): Unique identifier.
        x, y (int): Current coordinates (grid-cell centre when spawned).
        speed (int): Movement budget in units per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Assigned orders; the first one is active.
        special_case (bool): True when the current leg is a straight line
            (rider directly above/below or beside the target).
        log (list[dict]): Status-change records with keys ``event``,
            ``order_id``, ``time``, ``x``, ``y``, ``state``, ``rider_id``.
        path (list[tuple[int, int]]): Remaining waypoints of the current leg.
    """

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider and log its spawn event.

        Args:
            rider_id (int): Unique identifier.
            x (int | None): Initial x; defaults to the spawn cell centre.
            y (int | None): Initial y; defaults to the spawn cell centre.
            speed (int | None): Units per tick; defaults to the configured speed.

        Raises:
            ValueError: If the speed is not positive.
        """
        self.rider_id = int(rider_id)
        self.x = DEFAULT_SPAWN_X if x is None else int(x)
        self.y = DEFAULT_SPAWN_Y if y is None else int(y)
        self.speed = int(speed) if speed is not None else int(active_config()["rider_speed"])
        if self.speed <= 0:
            raise ValueError("rider speed must be positive")
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.path = []
        self.planner = PathPlanner()
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    def describe(self):
        """Return a one-line human-readable summary of the rider."""
        order_ids = [o.id for o in self.orders]
        return (f"Rider {self.rider_id}: pos=({self.x},{self.y}) "
                f"state={STATE_NAMES.get(self.state, self.state)} "
                f"speed={self.speed} orders={order_ids}")

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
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

    def move(self):
        """Advance the rider by one tick.

        An idle rider with an assigned order accepts it (state 0 -> 1) and
        starts moving within the same tick.  Moving riders spend ``speed``
        units along their planned waypoints.  On reaching the restaurant the
        state becomes 2 (delivering); on reaching the customer the order is
        completed and the state returns to 0 unless further orders are queued.
        """
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._start_pickup()

        budget = self.speed
        while budget > 0 and self.path:
            target_x, target_y = self.path[0]
            dx = target_x - self.x
            dy = target_y - self.y
            distance = abs(dx) + abs(dy)
            if distance <= budget:
                self.x, self.y = target_x, target_y
                budget -= distance
                self.path.pop(0)
            else:
                self._step_towards(dx, dy, budget)
                budget = 0

        if not self.path:
            self._leg_completed()

    def _step_towards(self, dx, dy, budget):
        """Move up to ``budget`` units along the axis with remaining offset."""
        if dx != 0:
            step = min(abs(dx), budget)
            self.x += step if dx > 0 else -step
        elif dy != 0:
            step = min(abs(dy), budget)
            self.y += step if dy > 0 else -step

    def _occupied_by_others(self):
        """Return positions of all other riders (used for conflict avoidance)."""
        riders = get_value("riders") or []
        return {r.position for r in riders if r is not self}

    def _plan_leg(self, goal):
        """Plan the path from the current position to ``goal``."""
        self.path = self.planner.plan(self.position, goal, self._occupied_by_others())
        self.special_case = self.planner.is_straight(self.position, goal)

    def _record(self, event, order_id):
        """Append a status-change record to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": _now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "rider_id": self.rider_id,
        }
        self.log.append(entry)
        logger.info("t=%s rider=%s event=%s order=%s", entry["time"],
                    self.rider_id, event, order_id)

    def _start_pickup(self):
        """Transition idle -> picking up for the first queued order."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.status = STATUS_PICKING_UP
        self._record("accepted_order", order.id)
        self._plan_leg(order.res_pos)

    def _leg_completed(self):
        """Handle arrival at the current leg destination."""
        if not self.orders:
            self.state = STATE_IDLE
            self.path = []
            self.special_case = False
            return

        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self._record("arrived_at_merchant", order.id)
            self.state = STATE_DELIVERING
            order.status = STATUS_DELIVERING
            self._plan_leg(order.cus_pos)
        elif self.state == STATE_DELIVERING:
            self.orders.pop(0)
            order.mark_completed(_now())
            completed = get_value("completed_orders")
            if completed is not None:
                completed.append(order)
            self._record("delivered_to_customer", order.id)
            if self.orders:
                self._start_pickup()
            else:
                self.state = STATE_IDLE
                self.path = []
                self.special_case = False
