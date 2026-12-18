"""Rider entity: state machine, movement along streets and event log.

Rider states:
    0 - idle: available for new orders.
    1 - picking up: driving to the restaurant.
    2 - delivering: driving to the customer.

Each call to ``move()`` advances the rider by one tick (``speed`` units).
"""

import logging

import config
import globalvar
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


class _Position(tuple):
    """An ``(x, y)`` tuple that can also be called to return itself.

    This lets ``rider.position`` be used both as a value
    (``rider.position == (x, y)``) and as a method (``rider.position()``).
    """

    def __call__(self):
        return tuple(self)


class Rider:
    """A delivery rider.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current X coordinate.
        y (int): Current Y coordinate.
        speed (int): Movement speed in units per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Assigned orders; index 0 is the active order.
        special_case (bool): True while travelling a straight (single-axis) leg.
        path (list[tuple[int, int]]): Remaining waypoints of the current leg.
        log (list[dict]): Status change history. Each entry has the keys
            "event", "order_id", "time", "x", "y", "state" and "rider_id".
        planner (PathPlanner): Path planner used by this rider.
        distance_travelled (int): Total distance moved so far.
    """

    def __init__(self, rider_id):
        """Create a rider at a spawn point on a road.

        Args:
            rider_id (int): Unique identifier assigned by the system.
        """
        self.rider_id = rider_id
        spawn = config.SPAWN_POINTS[(rider_id - 1) % len(config.SPAWN_POINTS)]
        self.x, self.y = spawn
        self.speed = config.DEFAULT_RIDER_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.log = []
        self.planner = PathPlanner()
        self.distance_travelled = 0
        self._record("spawn", None)
        logger.info("Rider %s spawned at (%s, %s)", rider_id, self.x, self.y)

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------
    @property
    def position(self):
        """_Position: Current ``(x, y)`` position (usable as value or call)."""
        return _Position((self.x, self.y))

    @property
    def state_name(self):
        """str: Human readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    @staticmethod
    def _current_tick():
        """Return the current simulated time."""
        return globalvar.get_value("tick", 0)

    def _record(self, event, order_id):
        """Append a status change entry to the rider's log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": self._current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "rider_id": self.rider_id,
        })

    def _occupied_positions(self):
        """Return positions of other idle riders (used to avoid conflicts)."""
        riders = globalvar.get_value("riders", [])
        return {tuple(r.position) for r in riders
                if r is not self and r.state == STATE_IDLE}

    def _plan_leg(self, target):
        """Compute the path to ``target`` and update the special-case flag."""
        current = (self.x, self.y)
        self.path = self.planner.plan(current, target,
                                      self._occupied_positions())
        self.special_case = self.planner.is_straight(current, target)

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _accept_order(self):
        """Idle -> picking up: start driving to the restaurant."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.set_status(order.STATUS_PICKING_UP)
        self._plan_leg(order.res_pos)
        self._record("accepted_order", order.id)
        logger.info("Rider %s accepted order %s", self.rider_id, order.id)

    def _complete_leg(self):
        """Handle arrival at the current leg's destination."""
        if not self.orders:
            self.state = STATE_IDLE
            self.path = []
            return

        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            # Picking up -> delivering: continuous path from restaurant onwards.
            self.state = STATE_DELIVERING
            order.set_status(order.STATUS_DELIVERING)
            self._plan_leg(order.cus_pos)
            self._record("arrived_at_merchant", order.id)
            logger.info("Rider %s picked up order %s", self.rider_id, order.id)
        elif self.state == STATE_DELIVERING:
            # Delivering -> idle: release the rider.
            self.orders.pop(0)
            order.complete(self._current_tick())
            self.state = STATE_IDLE
            self.path = []
            self.special_case = False
            self._record("delivered_to_customer", order.id)
            logger.info("Rider %s delivered order %s", self.rider_id, order.id)

    def _step_along(self, budget):
        """Move along the current path using up to ``budget`` units.

        Args:
            budget (int): Remaining movement units for this tick.

        Returns:
            int: Units left after movement.
        """
        while budget > 0 and self.path:
            target_x, target_y = self.path[0]
            dx = target_x - self.x
            dy = target_y - self.y
            if dx == 0 and dy == 0:
                self.path.pop(0)
                continue
            if dx != 0:
                step = min(abs(dx), budget)
                self.x += step if dx > 0 else -step
            else:
                step = min(abs(dy), budget)
                self.y += step if dy > 0 else -step
            budget -= step
            self.distance_travelled += step
            if self.x == target_x and self.y == target_y:
                self.path.pop(0)
        return budget

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick.

        Handles idle -> picking up when an order is waiting, moves along the
        current route, and processes arrivals at the restaurant and customer.
        """
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._accept_order()

        budget = self.speed
        while self.state != STATE_IDLE:
            if self.path:
                if budget <= 0:
                    break
                budget = self._step_along(budget)
            else:
                self._complete_leg()
