"""Rider model: state machine, movement along streets and delivery logs."""

import logging
import random

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

DEFAULT_SPEEDS = (50, 100)
MAX_WAIT_TICKS = 3

_planner = PathPlanner()


def _current_tick():
    """Read the current simulation tick from the global store.

    Returns:
        int: The current tick, or 0 if unavailable.
    """
    value = globalvar.get_value("tick")
    return value if isinstance(value, int) else 0


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current X coordinate.
        y (int): Current Y coordinate.
        speed (int): Movement in units per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Assigned orders; the first one is active.
        special_case (bool): True while the rider is yielding or waiting.
        path (list[tuple[int, int]]): Remaining waypoints of the route.
        log (list[dict]): Status change history.
    """

    def __init__(self, rider_id):
        """Create a rider on a random street point with a random speed.

        Args:
            rider_id (int): Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        config = globalvar.get_value("config") or {}
        speeds = list(config.get("speeds") or DEFAULT_SPEEDS)
        self.speed = random.choice(speeds)
        self.x, self.y = _planner.grid_map.random_road_node()
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.log = []
        self.wait_ticks = 0
        self._record("spawn", None)

    @property
    def position(self):
        """tuple[int, int]: Current (x, y) position."""
        return self.x, self.y

    @property
    def current_order(self):
        """Order | None: The order currently being served, if any."""
        return self.orders[0] if self.orders else None

    def _record(self, event, order_id):
        """Append an entry to the rider's status log.

        Args:
            event (str): Event name.
            order_id (int | None): Related order identifier.

        Returns:
            None
        """
        self.log.append({
            "tick": _current_tick(),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _plan(self, center):
        """Plan a street route from the current position to a cell center.

        Args:
            center (tuple[int, int]): Destination cell center.

        Returns:
            list[tuple[int, int]]: Waypoints; empty if no route is available.
        """
        goals = _planner.access_points(center)
        path = _planner.find_path((self.x, self.y), goals)
        if path is None:
            logger.warning("Rider %d found no route to %s", self.rider_id, center)
            return []
        return path

    def _accept_order(self, order):
        """Transition from idle to picking up for the given order.

        Args:
            order (Order): The order to start serving.

        Returns:
            None
        """
        self.state = PICKING_UP
        self.special_case = False
        order.status = "picking_up"
        self.path = self._plan(order.res_pos)
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self):
        """Handle arrival at the restaurant and head to the customer.

        Returns:
            None
        """
        order = self.orders[0]
        self._record("arrived_at_merchant", order.id)
        self.state = DELIVERING
        order.status = "delivering"
        self.path = self._plan(order.cus_pos)

    def _deliver(self):
        """Complete the active order and return to idle.

        Returns:
            None
        """
        order = self.orders.pop(0)
        order.complete(_current_tick())
        self._record("delivered_to_customer", order.id)
        self.state = IDLE
        self.path = []
        self.special_case = False
        self.wait_ticks = 0

    def _is_blocked(self):
        """Decide whether the next waypoint is held by a higher-priority rider.

        Only riders with a lower identifier can block this rider, which keeps
        the waiting relation acyclic and prevents deadlock. Waiting is capped
        by MAX_WAIT_TICKS to avoid starvation.

        Returns:
            bool: True if the rider should wait this tick.
        """
        if not self.path or self.wait_ticks >= MAX_WAIT_TICKS:
            return False
        next_point = self.path[0]
        for other in globalvar.get_value("riders") or []:
            if other is self or other.rider_id > self.rider_id:
                continue
            if other.position == next_point:
                return True
        return False

    def _travel(self):
        """Move along the planned path by up to ``speed`` units.

        Returns:
            int: Distance actually travelled this tick.
        """
        budget = self.speed
        moved = 0
        while budget > 0 and self.path:
            next_point = self.path[0]
            dx = next_point[0] - self.x
            dy = next_point[1] - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = next_point
                self.path.pop(0)
            else:
                dist = budget
                if dx:
                    self.x += dist if dx > 0 else -dist
                else:
                    self.y += dist if dy > 0 else -dist
            budget -= dist
            moved += dist
        if moved:
            self.wait_ticks = 0
            if self.orders and self.state in (PICKING_UP, DELIVERING):
                self.orders[0].distance += moved
        return moved

    def move(self):
        """Advance the rider by one tick, applying state transitions.

        Returns:
            int: Distance travelled during this tick.
        """
        if self.state == IDLE:
            if not self.orders:
                return 0
            self._accept_order(self.orders[0])
        if self.path and self._is_blocked():
            self.special_case = True
            self.wait_ticks += 1
            return 0
        moved = self._travel()
        if self.path:
            return moved
        if self.state == PICKING_UP and self.orders:
            self._arrive_at_merchant()
        elif self.state == DELIVERING and self.orders:
            self._deliver()
        return moved

    def to_dict(self):
        """Serialize the rider for persistence.

        Returns:
            dict: JSON-serializable representation of the rider.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES[self.state],
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "log": list(self.log),
        }
