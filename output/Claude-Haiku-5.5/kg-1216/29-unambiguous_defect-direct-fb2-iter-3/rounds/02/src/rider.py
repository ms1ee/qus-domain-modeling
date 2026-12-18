"""Rider model for the food delivery dispatch simulator.

A rider moves over the road network one unit at a time. Every tick it advances
up to ``speed`` units along its current route. A route is a list of waypoints
``(node, tag)``: the rider's position, the path to the restaurant (the waypoint
tagged ``merchant``) and the path to the customer (tagged ``customer``).

Riders process their orders one after another. The first order in ``orders``
is the active one. A rider that starts off an intersection first drives to the
nearest intersection before it plans its order route.
"""

import logging

import globalvar
from order_model import STATUS_COMPLETED, STATUS_DELIVERING, STATUS_PICKING_UP
from path_planner import CELL_SIZE, MAP_SIZE, PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

TAG_MERCHANT = "merchant"
TAG_CUSTOMER = "customer"
MAX_LOG_ENTRIES = 10000
DEFAULT_DELIVERY_FEE = 50
DEFAULT_SPEED = 10
# Cell centre of the first grid cell: a road point that is not an
# integer-hundred (restaurant/customer) location.
DEFAULT_START = (50, 50)


def default_speed(rider_id):
    """Return the default speed (units per tick) of a rider."""
    return DEFAULT_SPEED


def is_on_road(x, y):
    """Return True if the point is a road point inside the map.

    Points whose coordinates are both integer hundreds (100, 200, ...) are
    restaurant/customer locations; every other point inside the map is a road.
    """
    if not (0 <= x <= MAP_SIZE and 0 <= y <= MAP_SIZE):
        return False
    return not (x % CELL_SIZE == 0 and y % CELL_SIZE == 0)


def nearest_intersection(point):
    """Return the road intersection closest to a point."""
    x, y = point
    floor_x = (x // CELL_SIZE) * CELL_SIZE
    ceil_x = min(floor_x + CELL_SIZE, MAP_SIZE) if x % CELL_SIZE else floor_x
    floor_y = (y // CELL_SIZE) * CELL_SIZE
    ceil_y = min(floor_y + CELL_SIZE, MAP_SIZE) if y % CELL_SIZE else floor_y
    candidates = [
        (a, b)
        for a in {floor_x, ceil_x}
        for b in {floor_y, ceil_y}
        if PathPlanner.is_node(a, b)
    ]
    return min(candidates, key=lambda node: (PathPlanner.manhattan(node, point), node))


def _now():
    """Return the current simulated tick."""
    return globalvar.get_value("time", 0)


def _delivery_fee():
    """Return the configured fee credited for each completed delivery."""
    config = globalvar.get_value("config", {}) or {}
    return config.get("delivery_fee", DEFAULT_DELIVERY_FEE)


class Rider:
    """A delivery rider with position, speed, state and assigned orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units (0-800).
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; the first one is the active order.
        special_case: True during a tick in which the rider reached a
            restaurant or customer location.
        log: Chronological list of event dictionaries with keys ``event``,
            ``order_id``, ``time``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id, x=DEFAULT_START[0], y=DEFAULT_START[1], speed=None):
        """Create a rider and log its ``spawn`` event.

        Args:
            rider_id: Unique integer identifier.
            x: Starting x coordinate (must be a road point).
            y: Starting y coordinate (must be a road point).
            speed: Speed in units per tick; defaults to ``default_speed``.

        Raises:
            ValueError: If the speed is not positive or the start is off-road.
        """
        if speed is None:
            speed = default_speed(rider_id)
        if int(speed) <= 0:
            raise ValueError("rider speed must be positive")
        if not is_on_road(int(x), int(y)):
            raise ValueError(f"rider must start on a road, got ({x}, {y})")
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._route = []
        self._started = False
        self._record("spawn", None)
        logger.info("Rider %s spawned at (%s, %s), speed %s", self.rider_id, self.x, self.y, self.speed)

    def __repr__(self):
        return f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), state={self.state})"

    @property
    def started(self):
        """True while the rider is executing the route of its active order."""
        return self._started

    def _record(self, event, order_id):
        """Append an event to the rider log, trimming old entries if needed."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": _now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        overflow = len(self.log) - MAX_LOG_ENTRIES
        if overflow > 0:
            del self.log[:overflow]

    @staticmethod
    def build_route(start, res_pos, cus_pos, avoid=None):
        """Build the complete waypoint route for one order.

        The route is the concatenation of the path from ``start`` to the
        restaurant and the path from the restaurant to the customer. The
        restaurant waypoint is tagged ``merchant`` and the customer waypoint
        ``customer``. If restaurant and customer coincide, the customer tag is
        placed on an extra waypoint at the same node.

        Args:
            start: ``(x, y)`` intersection where the route begins.
            res_pos: Restaurant intersection.
            cus_pos: Customer intersection.
            avoid: Optional collection of points to route around.

        Returns:
            List of ``(node, tag)`` tuples, where tag is None or a TAG constant.
        """
        res_pos = tuple(res_pos)
        cus_pos = tuple(cus_pos)
        nodes = [tuple(start)] + PathPlanner.plan(start, res_pos, avoid)
        route = [(node, None) for node in nodes]
        route[-1] = (route[-1][0], TAG_MERCHANT)

        legs = PathPlanner.plan(res_pos, cus_pos, avoid)
        route.extend((node, None) for node in legs)
        if legs:
            route[-1] = (route[-1][0], TAG_CUSTOMER)
        else:
            route.append((cus_pos, TAG_CUSTOMER))
        return route

    def next_node(self):
        """Return the point the rider is currently heading to.

        If the rider has no route, its own position is returned.
        """
        if self._route:
            return self._route[0][0]
        return (self.x, self.y)

    def move(self):
        """Advance the rider by one tick.

        Handles idle-to-picking-up activation, unit movement along the route
        and the state transitions on reaching the restaurant and the customer.
        """
        now = _now()
        self.special_case = False

        if not self.orders:
            self._route = []
            self._started = False
            self.state = STATE_IDLE
            return

        if not self._started:
            self._start_order(self.orders[0])

        steps = self.speed
        while steps > 0 and self._route:
            node, tag = self._route[0]
            if (self.x, self.y) == node:
                self._route.pop(0)
                self._on_waypoint(tag, now)
                continue
            self._step_towards(node)
            if self.orders:
                self.orders[0].distance_travelled += 1
            steps -= 1

    def _start_order(self, order):
        """Activate ``order``: plan its route and move to picking-up state.

        A rider that is not yet on an intersection first drives to the nearest
        intersection, which is the first waypoint of the route.
        """
        avoid = {
            (rider.x, rider.y)
            for rider in (globalvar.get_value("riders") or [])
            if rider is not self and rider.orders
        }
        position = (self.x, self.y)
        if PathPlanner.is_node(self.x, self.y):
            start = position
        else:
            start = nearest_intersection(position)
        self._route = Rider.build_route(start, order.res_pos, order.cus_pos, avoid)
        self._started = True
        self.state = STATE_PICKING_UP
        order.status = STATUS_PICKING_UP
        self._record("accepted_order", order.id)

    def _on_waypoint(self, tag, now):
        """Process the arrival at a waypoint that carries a tag."""
        if tag is None or not self.orders:
            return
        if tag == TAG_MERCHANT:
            order = self.orders[0]
            self.state = STATE_DELIVERING
            self.special_case = True
            order.status = STATUS_DELIVERING
            self._record("arrived_at_merchant", order.id)
        elif tag == TAG_CUSTOMER:
            self.special_case = True
            order = self.orders.pop(0)
            order.complete(now)
            globalvar.set_value("funds", globalvar.get_value("funds", 0) + _delivery_fee())
            self._started = False
            self._record("delivered_to_customer", order.id)
            if self.orders:
                self._start_order(self.orders[0])
            else:
                self.state = STATE_IDLE

    def _step_towards(self, node):
        """Move exactly one unit towards a route node (x axis first)."""
        tx, ty = node
        if self.x != tx:
            self.x += 1 if tx > self.x else -1
        elif self.y != ty:
            self.y += 1 if ty > self.y else -1

    def check(self):
        """Return a list of consistency problems found for this rider."""
        issues = []
        if not PathPlanner.in_bounds(self.x, self.y):
            issues.append(f"rider {self.rider_id} is outside the map at ({self.x}, {self.y})")
        for order in self.orders:
            if order.status == STATUS_COMPLETED:
                issues.append(f"rider {self.rider_id} still holds completed order {order.id}")
            if order.rider_id != self.rider_id:
                issues.append(f"order {order.id} is held by rider {self.rider_id} but assigned to {order.rider_id}")
        if self.state == STATE_IDLE and self._started:
            issues.append(f"rider {self.rider_id} is idle but has an active route")
        if self.state != STATE_IDLE and not self.orders:
            issues.append(f"rider {self.rider_id} is busy without orders")
        if self._started and not self._route:
            issues.append(f"rider {self.rider_id} is started without a route")
        return issues

    def repair(self):
        """Fix inconsistent internal state and return descriptions of fixes."""
        messages = []
        kept = [
            order for order in self.orders
            if order.status != STATUS_COMPLETED and order.rider_id == self.rider_id
        ]
        if len(kept) != len(self.orders):
            messages.append(f"rider {self.rider_id}: removed invalid orders")
            self.orders = kept
        if self._started and not self._route:
            self._started = False
            messages.append(f"rider {self.rider_id}: cleared route without waypoints")
        if self._started and self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            messages.append(f"rider {self.rider_id}: restored busy state")
        if not self.orders and (self.state != STATE_IDLE or self._route or self._started):
            self.state = STATE_IDLE
            self._route = []
            self._started = False
            messages.append(f"rider {self.rider_id}: reset to idle")
        return messages

    def to_dict(self):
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
