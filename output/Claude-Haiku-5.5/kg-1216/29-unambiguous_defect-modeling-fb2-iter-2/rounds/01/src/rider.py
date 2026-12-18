"""Rider entity: state machine, street movement and event logging."""

import logging
import random

import globalvar
import grid
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

MIN_RIDER_SPEED = 5
MAX_RIDER_SPEED = 10
MAX_LOG_ENTRIES = 5000

_PLANNER = PathPlanner()


def _now():
    """Return the current simulated time in ticks."""
    return int(globalvar.get_value("simulated_time", 0))


def _spawn_candidates():
    """Return road points that are not restaurant/customer locations.

    Restaurant and customer locations are points where both coordinates are
    integer hundreds. Riders start at the midpoint of a street segment, which
    lies on a road but is not such a location.
    """
    step = grid.CELL_SIZE
    half = step // 2
    points = []
    for x in range(0, grid.MAP_SIZE, step):
        for y in range(0, grid.MAP_SIZE + 1, step):
            points.append((x + half, y))
    for x in range(0, grid.MAP_SIZE + 1, step):
        for y in range(0, grid.MAP_SIZE, step):
            points.append((x, y + half))
    return points


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (always on a street).
        speed: Movement in units per tick.
        state: IDLE (0), PICKING_UP (1) or DELIVERING (2).
        orders: Active orders assigned to this rider.
        special_case: True while moving directly toward a target on the
            same vertical or horizontal line.
        current_order: The order currently being served, or None.
        path: Remaining waypoints of the current route.
        distance_traveled: Total distance moved in units.
        completed_count: Number of orders delivered by this rider.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id):
        """Create a rider on a street with a reasonable random speed.

        Args:
            rider_id: Unique integer identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = random.choice(_spawn_candidates())
        self.speed = random.randint(MIN_RIDER_SPEED, MAX_RIDER_SPEED)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.current_order = None
        self.path = []
        self.distance_traveled = 0
        self.completed_count = 0
        self.log = []
        self._record(EVENT_SPAWN, None)

    @property
    def position(self):
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self):
        """Advance the rider by one tick.

        Handles idle-to-picking-up transitions when an order is accepted,
        movement along the planned route, and the arrival events at the
        restaurant and at the customer.
        """
        if self.state == IDLE:
            if not self.orders:
                return
            self._accept_next_order()
        if self.state in (PICKING_UP, DELIVERING) and self.current_order is not None:
            self._travel_tick()

    def _record(self, event, order_id):
        """Append an event entry to the rider log, trimming old entries."""
        entry = {
            "time": _now(),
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
        logger.debug("Rider %s event %s order=%s", self.rider_id, event, order_id)

    def _nearest_pending_order(self):
        """Return the queued order whose restaurant is closest to the rider."""
        return min(
            self.orders,
            key=lambda o: (grid.manhattan(self.position, o.restaurant_pos), o.id),
        )

    def _accept_next_order(self):
        """Start serving the nearest queued order."""
        order = self._nearest_pending_order()
        self.current_order = order
        order.mark_picking_up()
        self.state = PICKING_UP
        self._record(EVENT_ACCEPTED, order.id)
        self._plan_route(order.restaurant_pos)

    def _plan_route(self, target):
        """Compute the route from the current position to ``target``."""
        route = _PLANNER.plan(self.position, target)
        self.path = route[1:]
        self.special_case = _PLANNER.is_direct(self.position, target)

    def _travel_tick(self):
        """Move along the route and process arrivals for one tick."""
        self._step_along_path()
        while self.path and self.path[0] == self.position:
            self.path.pop(0)
        if self.path:
            return
        if self.state == PICKING_UP:
            self._arrive_at_restaurant()
        elif self.state == DELIVERING:
            self._deliver()

    def _step_along_path(self):
        """Spend this tick's movement budget along the waypoint list."""
        budget = self.speed
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx == 0 and dy == 0:
                self.path.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            self.distance_traveled += step

    def _arrive_at_restaurant(self):
        """Handle pickup completion and begin the trip to the customer."""
        order = self.current_order
        self.state = DELIVERING
        order.mark_delivering()
        self._record(EVENT_ARRIVED, order.id)
        self._plan_route(order.customer_pos)
        if not self.path:
            self._deliver()

    def _deliver(self):
        """Complete the current order and release the rider to idle."""
        order = self.current_order
        order.complete(_now())
        self._record(EVENT_DELIVERED, order.id)
        if order in self.orders:
            self.orders.remove(order)
        self.completed_count += 1
        self.current_order = None
        self.state = IDLE
        self.path = []
        self.special_case = False
