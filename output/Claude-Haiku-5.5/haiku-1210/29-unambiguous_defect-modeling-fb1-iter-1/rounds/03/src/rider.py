"""Rider entity: movement, state machine, and event logging.

A rider moves along streets toward the current target waypoint. Orders are
assigned by appending them to ``rider.orders``; the rider then runs the
state machine:

* Idle (0) -> Picking Up (1) when it accepts the first queued order.
* Picking Up (1) -> Delivering (2) on reaching the restaurant.
* Delivering (2) -> Idle (0) on reaching the customer.
"""

import logging
import random

import config
from globalvar import get_value, set_value
from path_planner import PathPlanner, TAG_CUSTOMER, TAG_RESTAURANT, TAG_NONE

logger = logging.getLogger(__name__)

STATE_NAMES = {
    config.STATE_IDLE: "idle",
    config.STATE_PICKING_UP: "picking up",
    config.STATE_DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

_planner = PathPlanner()


def _current_tick():
    """Return the simulation tick stored in the global variables."""
    return get_value("currentTick", 0)


def _nearest_multiple(value):
    """Return the multiple of the cell size nearest to ``value`` (clamped)."""
    return PathPlanner.snap_to_node(value)


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current X coordinate.
        y (int): Current Y coordinate.
        speed (int): Distance units travelled per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list): Assigned orders; the first one is the active order.
        special_case (bool): True while the rider is yielding to another rider.
        route (list): Remaining waypoints ``(x, y, tag)``.
        log (list): Status-change entries (dicts with "event" and "order_id").
        distance_travelled (int): Total distance moved in units.
    """

    def __init__(self, rider_id):
        """Create a rider at a random road position in the idle state.

        Args:
            rider_id: Unique integer identifier assigned by the system.
        """
        self.rider_id = rider_id
        self.x, self.y = PathPlanner.random_road_point()
        self.speed = random.choice(config.SPEED_OPTIONS)
        self.state = config.STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.wait_ticks = 0
        self.distance_travelled = 0
        self.log = []
        self._record(EVENT_SPAWN, None)
        logger.info("Rider #%d spawned at (%d, %d) speed %d",
                    self.rider_id, self.x, self.y, self.speed)

    @property
    def position(self):
        """Return the current position as a tuple ``(x, y)``."""
        return (self.x, self.y)

    def status_text(self):
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self):
        """Advance the rider by one tick.

        Handles order acceptance, movement along the route, arrival at the
        restaurant, and delivery to the customer. Each status change is
        recorded in :attr:`log`.
        """
        if not self.orders:
            self.state = config.STATE_IDLE
            self.route = []
            self.special_case = False
            self.wait_ticks = 0
            return

        if self.state == config.STATE_IDLE:
            self._accept_order(self.orders[0])
        elif not self.route:
            self._restore_route()

        budget = self.speed
        while self.route:
            target_x, target_y, tag = self.route[0]
            if (self.x, self.y) == (target_x, target_y):
                self.route.pop(0)
                if tag == TAG_RESTAURANT:
                    self._arrive_at_merchant()
                elif tag == TAG_CUSTOMER:
                    self._deliver()
                    return
                continue
            if budget <= 0:
                break
            distance = abs(target_x - self.x) + abs(target_y - self.y)
            step = min(budget, distance)
            # Conflict avoidance: do not step onto a point occupied by
            # another rider until the wait limit is reached (deadlock guard).
            if (step == distance
                    and self._is_occupied(target_x, target_y)
                    and self.wait_ticks < config.MAX_WAIT_TICKS):
                self.wait_ticks += 1
                self.special_case = True
                logger.debug("Rider #%d yielding at (%d, %d)",
                             self.rider_id, target_x, target_y)
                return
            self._step_towards(target_x, target_y, step)
            budget -= step
            self.distance_travelled += step
            self.wait_ticks = 0
            self.special_case = False

    def recover(self):
        """Reset transient movement data after an unexpected error.

        The order list and state are preserved; the route is rebuilt from the
        active order when the rider is already on a delivery.
        """
        self.route = []
        self.wait_ticks = 0
        self.special_case = False
        if self.orders and self.state != config.STATE_IDLE:
            self._restore_route()

    def _ensure_on_road(self):
        """Snap an off-street position to the nearest street.

        Only the coordinate that is not on a street line is moved, so a rider
        already on a street keeps its exact position.
        """
        if PathPlanner.is_road(self.x, self.y):
            return
        if self.x % config.CELL_SIZE == 0 or self.y % config.CELL_SIZE == 0:
            self.x = max(config.COORD_MIN, min(config.MAP_SIZE, self.x))
            self.y = max(config.COORD_MIN, min(config.MAP_SIZE, self.y))
            return
        # Neither coordinate lies on a street line; move the X coordinate.
        self.x = _nearest_multiple(self.x)
        logger.info("Rider #%d snapped onto street at (%d, %d)",
                    self.rider_id, self.x, self.y)

    def _accept_order(self, order):
        """Accept the active order and plan the route from the current spot."""
        self._ensure_on_road()
        self.state = config.STATE_PICKING_UP
        order.mark_picking_up()
        waypoints, distance = _planner.plan_route(
            self.position, order.res_pos, order.cus_pos)
        self.route = waypoints
        order.distance = float(distance)
        self._record(EVENT_ACCEPTED, order.id)
        logger.info("Rider #%d accepted order #%d", self.rider_id, order.id)

    def _arrive_at_merchant(self):
        """Switch to the delivering state after reaching the restaurant."""
        self.state = config.STATE_DELIVERING
        order = self.orders[0]
        order.mark_delivering()
        self._record(EVENT_ARRIVED, order.id)

    def _deliver(self):
        """Complete the active order and return to the idle state."""
        order = self.orders.pop(0)
        order.complete(_current_tick())
        self.route = []
        self.state = config.STATE_IDLE
        set_value("funds", int(get_value("funds", 0) or 0) + config.DELIVERY_FEE)
        self._record(EVENT_DELIVERED, order.id)
        logger.info("Rider #%d delivered order #%d", self.rider_id, order.id)

    def _restore_route(self):
        """Rebuild the route toward the goal implied by the current state."""
        if not self.orders:
            return
        self._ensure_on_road()
        order = self.orders[0]
        if self.state == config.STATE_DELIVERING:
            self.route = self._route_to(order.cus_pos, TAG_CUSTOMER)
        elif self.state == config.STATE_PICKING_UP:
            self.route = self._route_to(order.res_pos, TAG_RESTAURANT)

    def _route_to(self, point, tag):
        """Return waypoints from the current position to ``point``."""
        path, _ = _planner.find_path(self.position, point)
        if not path:
            path = [point]
        waypoints = [(p[0], p[1], TAG_NONE) for p in path[:-1]]
        waypoints.append((point[0], point[1], tag))
        return waypoints

    def _is_occupied(self, x, y):
        """Return True when another rider currently stands at ``(x, y)``."""
        for other in get_value("riders", []) or []:
            if other is not self and other.x == x and other.y == y:
                return True
        return False

    def _step_towards(self, target_x, target_y, step):
        """Move ``step`` units along the axis that leads to the target."""
        if target_x != self.x:
            sign = 1 if target_x > self.x else -1
            self.x += sign * step
        else:
            sign = 1 if target_y > self.y else -1
            self.y += sign * step

    def _record(self, event, order_id):
        """Append a status-change entry to :attr:`log`.

        Args:
            event: One of the EVENT_* constants.
            order_id: Related order id, or None.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
        })
