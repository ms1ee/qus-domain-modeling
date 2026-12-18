"""Rider model: state machine, route execution and event logging.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (en route to a restaurant)
    2 - delivering (en route to a customer)

Points at integer hundreds in both coordinates are restaurant/customer
locations. Every other point on a street is a road point, and riders are
spawned on such road points. ``special_case`` flags riders that are at a
special location (currently: between two intersections while moving).

Riders move along streets one tick at a time. Each tick a rider can travel up
to ``speed`` units along its planned route, which is a list of street
waypoints. A waypoint may carry a stop tag (merchant pickup or customer
delivery) that triggers the corresponding state transition and log entry.

Orders may be assigned either through :meth:`Rider.accept_order` or by
appending them to ``rider.orders`` directly; in both cases the acceptance is
logged once and the route is planned during the next :meth:`Rider.move`.
"""

import logging
import math
import random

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


def _current_tick():
    """Return the current simulated tick from the global store."""
    return globalvar.get_value("tick", 0)


def _random_road_point():
    """Return a random point on a street that is not an intersection.

    One coordinate is a multiple of the grid step (a street line) and the
    other is offset by 10-90 units from the nearest grid line, so the point is
    a road but not a restaurant/customer location.
    """
    step = PathPlanner.step
    fixed = random.randrange(0, PathPlanner.limit + 1, step)
    base = random.randrange(0, PathPlanner.limit, step)
    offset = random.randrange(10, step, 10)
    if random.random() < 0.5:
        return fixed, base + offset
    return base + offset, fixed


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current coordinates (0-800).
        speed: Movement speed in units per tick.
        state: Integer enum 0 (idle), 1 (picking up) or 2 (delivering).
        orders: List of assigned Order objects.
        special_case: Flag for special location states (False at spawn).
        log: List of dict entries with keys ``event``, ``order_id``, ``tick``,
            ``x``, ``y``, ``state`` and ``rider_id``.
    """

    def __init__(self, rider_id):
        """Create a rider on a random road point.

        Args:
            rider_id: Unique integer identifier for the rider.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = _random_road_point()
        self.speed = random.randint(config.MIN_SPEED, config.MAX_SPEED)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._path = []  # list of (x, y, stop) where stop is None or (kind, order)
        self._announced = []  # orders whose acceptance has been logged
        self._record("spawn", None)

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={self.state_name()}, orders={len(self.orders)})")

    def state_name(self):
        """Return a human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def is_available(self):
        """Return True if the rider can accept another order."""
        return len(self.orders) < config.MAX_ORDERS_PER_RIDER

    def planned_points(self):
        """Return the current position followed by every remaining waypoint."""
        return [(self.x, self.y)] + [(p[0], p[1]) for p in self._path]

    def remaining_distance(self):
        """Return the remaining route length in map units."""
        return PathPlanner.path_length((self.x, self.y),
                                       [(p[0], p[1]) for p in self._path])

    def estimated_ticks(self):
        """Return the estimated number of ticks needed to finish the route."""
        distance = self.remaining_distance()
        if distance == 0 or self.speed <= 0:
            return 0
        return math.ceil(distance / self.speed)

    def accept_order(self, order):
        """Accept an order: append it to ``orders``, replan and log the event.

        Args:
            order: Order object to add to this rider's list.

        Raises:
            ValueError: If the order is already assigned to this rider.
        """
        if any(o is order for o in self.orders):
            raise ValueError(f"order {order.id} already assigned to rider {self.rider_id}")
        self.orders.append(order)
        self._sync_new_orders()

    def _is_announced(self, order):
        return any(o is order for o in self._announced)

    def _sync_new_orders(self):
        """Log and plan every order that has been added but not yet announced.

        Returns:
            True if at least one new order was processed.
        """
        new_orders = [o for o in self.orders if not self._is_announced(o)]
        for order in new_orders:
            self._announced.append(order)
            self.rebuild_route()
            self._record("accepted_order", order.id)
        return bool(new_orders)

    def _street_endpoints(self):
        """Return the two intersections bounding the street segment the rider is on."""
        step = config.NODE_STEP
        if self.x % step == 0:  # vertical street: x is a grid line
            lo = self.y // step * step
            return [(self.x, lo), (self.x, min(lo + step, config.MAP_SIZE))]
        lo = self.x // step * step  # horizontal street: y is a grid line
        return [(lo, self.y), (min(lo + step, config.MAP_SIZE), self.y)]

    def _plan_from(self, anchor, stops, blocked):
        """Plan waypoints from an intersection through every stop.

        Args:
            anchor: Intersection where planning starts (excluded from output).
            stops: List of ``(position, kind, order)`` tuples.
            blocked: Intersections to avoid when possible.

        Returns:
            List of ``(x, y, stop)`` waypoints.
        """
        path = []
        current = anchor
        pending = list(stops)
        while pending:
            index = min(range(len(pending)),
                        key=lambda i: PathPlanner.manhattan(current, pending[i][0]))
            position, kind, order = pending.pop(index)
            leg = PathPlanner.find_path(current, position, blocked)
            for px, py in leg[:-1]:
                path.append((px, py, None))
            last_x, last_y = leg[-1]
            path.append((last_x, last_y, (kind, order)))
            current = position
        return path

    def rebuild_route(self):
        """Recompute the multi-destination route for all assigned orders.

        Stops are generated from order progress: a merchant stop for each order
        not yet picked up and a customer stop for each picked-up order. Stops are
        visited greedily by nearest Manhattan distance. A rider on a street
        between intersections may leave toward either bounding intersection; the
        option with the shortest total route is kept.
        """
        stops = []
        for order in self.orders:
            if order.picked_up:
                stops.append((order.cus_pos, "customer", order))
            else:
                stops.append((order.res_pos, "merchant", order))

        blocked = set()
        for other in globalvar.get_value("riders", []) or []:
            if other is not self and not other.orders:
                blocked.add((other.x, other.y))

        if PathPlanner.is_intersection(self.x, self.y):
            options = [((self.x, self.y), [])]
        else:
            options = []
            for ex, ey in self._street_endpoints():
                options.append(((ex, ey), [(ex, ey, None)]))

        best_cost = None
        best_path = []
        for anchor, prefix in options:
            full = prefix + self._plan_from(anchor, stops, blocked)
            cost = PathPlanner.path_length((self.x, self.y),
                                           [(p[0], p[1]) for p in full])
            if best_cost is None or cost < best_cost:
                best_cost = cost
                best_path = full

        self._path = best_path
        self._update_state()

    def move(self):
        """Advance the rider by one tick.

        Newly assigned orders are logged and planned first. The rider then
        travels up to ``speed`` units along its route. Reaching a stop triggers
        the pickup or delivery transition. Idle riders stay put.
        """
        self._sync_new_orders()
        if not self._path and self.orders:
            self.rebuild_route()

        remaining = self.speed
        while remaining > 0 and self._path:
            target_x, target_y, stop = self._path[0]
            dx = target_x - self.x
            dy = target_y - self.y
            distance = abs(dx) + abs(dy)
            if distance <= remaining:
                self.x, self.y = target_x, target_y
                remaining -= distance
                self._path.pop(0)
                if stop is not None:
                    self._handle_stop(stop)
            else:
                if dx != 0:
                    self.x += remaining if dx > 0 else -remaining
                else:
                    self.y += remaining if dy > 0 else -remaining
                remaining = 0

        self.special_case = not PathPlanner.is_intersection(self.x, self.y)
        if not self.orders:
            self.state = STATE_IDLE

    def _update_state(self):
        """Derive the rider state from its orders and next stop."""
        if not self.orders:
            self.state = STATE_IDLE
            return
        next_kind = None
        for _, _, stop in self._path:
            if stop is not None:
                next_kind = stop[0]
                break
        self.state = STATE_DELIVERING if next_kind == "customer" else STATE_PICKING_UP

    def _handle_stop(self, stop):
        """Process arrival at a merchant or customer stop.

        Args:
            stop: Tuple ``(kind, order)`` where kind is ``"merchant"`` or ``"customer"``.
        """
        kind, order = stop
        if kind == "merchant":
            order.mark_picked_up(_current_tick())
            self.rebuild_route()
            self._record("arrived_at_merchant", order.id)
        elif kind == "customer":
            if not any(o is order for o in self.orders):
                logger.warning("Rider %s reached customer of unknown order %s",
                               self.rider_id, order.id)
                return
            self.orders = [o for o in self.orders if o is not order]
            self._announced = [o for o in self._announced if o is not order]
            order.mark_completed(_current_tick())
            self.rebuild_route()
            self._record("delivered_to_customer", order.id)
        else:
            logger.error("Unknown stop kind %r for rider %s", kind, self.rider_id)

    def _record(self, event, order_id):
        """Append a status-change entry to the rider's log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s (order %s) at (%s, %s)",
                     self.rider_id, event, order_id, self.x, self.y)
