"""Rider model: state machine, street-bound movement and event logging."""

import logging

import globalvar
import settings
from order_model import ORDER_COMPLETED, ORDER_PICKING_UP
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

KIND_PICKUP = "pickup"
KIND_DROPOFF = "dropoff"


class Rider:
    """A delivery rider moving along the street grid.

    Attributes:
        rider_id: unique non-negative integer identifier.
        x, y: current integer coordinates (0-800).
        speed: distance units travelled per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Order objects assigned to this rider and not yet completed.
        special_case: True while the remaining route is a straight run
            (the rider is directly above, below or beside its next target).
        route: upcoming points in travel order.
        stops: pending pickup/dropoff stops, aligned with the route order.
        log: list of event dicts. Each has "event" and "order_id" keys plus
            "time", "x", "y", "state" and "rider_id".
        distance_travelled: total distance moved so far.
    """

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider and register it in the global roster.

        Args:
            rider_id: unique non-negative integer.
            x: optional starting x; defaults to a free cell centre.
            y: optional starting y.
            speed: optional speed in units per tick; defaults from settings.

        Raises:
            ValueError: for invalid id, out-of-map position or non-positive speed.
        """
        if not isinstance(rider_id, int) or isinstance(rider_id, bool) or rider_id < 0:
            raise ValueError("rider_id must be a non-negative integer")
        self.rider_id = rider_id
        self._planner = PathPlanner()
        self._accepted = set()

        if x is None or y is None:
            x, y = self.find_spawn_point()
        x, y = int(x), int(y)
        if not (0 <= x <= settings.MAP_SIZE and 0 <= y <= settings.MAP_SIZE):
            raise ValueError("rider position (%d,%d) is outside the map" % (x, y))
        self.x = x
        self.y = y

        if speed is None:
            speeds = settings.RIDER_SPEEDS
            speed = speeds[rider_id % len(speeds)]
        speed = int(speed)
        if speed <= 0:
            raise ValueError("speed must be positive")
        self.speed = speed

        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.stops = []
        self.log = []
        self.distance_travelled = 0
        self._register()
        self.log_event("spawn", None)

    def _register(self):
        """Add this rider to the global roster, replacing any rider with the same id."""
        roster = globalvar.get_value("riders")
        if roster is None:
            roster = []
            globalvar.set_value("riders", roster)
        roster[:] = [r for r in roster if r.rider_id != self.rider_id]
        roster.append(self)

    def _candidate_spawn_points(self):
        """Return candidate spawn points on roads in the interior of city blocks.

        Cell centres such as (50, 50) are neither restaurant points (integer
        hundreds) nor on a street line, so they are valid road locations that
        do not coincide with any order location.

        Returns:
            list[tuple[int, int]]
        """
        step = settings.INTERSECTION_STEP
        half = step // 2
        size = settings.MAP_SIZE
        return [
            (x + half, y + half)
            for y in range(0, size, step)
            for x in range(0, size, step)
        ]

    def find_spawn_point(self):
        """Choose a starting point with the fewest riders, nearest map centre first.

        Returns:
            tuple[int, int]: the chosen spawn point.
        """
        load = {}
        for other in globalvar.get_value("riders") or []:
            if other.rider_id == self.rider_id:
                continue
            key = (other.x, other.y)
            load[key] = load.get(key, 0) + 1
        centre = (settings.MAP_SIZE // 2, settings.MAP_SIZE // 2)
        return min(
            self._candidate_spawn_points(),
            key=lambda node: (load.get(node, 0), self._planner.manhattan(node, centre), node),
        )

    def log_event(self, event, order_id):
        """Append a timestamped event record to the rider log.

        Args:
            event: one of "spawn", "accepted_order", "arrived_at_merchant",
                "delivered_to_customer".
            order_id: id of the related order, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": globalvar.get_value("tick", 0),
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "rider_id": self.rider_id,
        }
        self.log.append(entry)
        logger.debug("rider #%d %s order=%s", self.rider_id, event, order_id)

    def _pending_orders(self):
        """Return assigned orders that have not yet been accepted into the route."""
        return [o for o in self.orders if o.id not in self._accepted and o.status != ORDER_COMPLETED]

    def free_point(self):
        """Return the point where this rider will be free to take new work.

        Returns:
            tuple[int, int]: the customer of the last pending order, the last
            planned point, or the current position.
        """
        pending = self._pending_orders()
        if pending:
            return tuple(pending[-1].cus_pos)
        if self.route:
            return self.route[-1]
        return (self.x, self.y)

    def remaining_distance(self):
        """Return the distance still to travel along the planned route.

        Returns:
            int: total Manhattan distance of the remaining route.
        """
        return self._planner.route_distance((self.x, self.y), self.route)

    def _route_from_node(self, node, order):
        """Return intersections from an intersection node through the order's legs.

        Args:
            node: (x, y) intersection where travel begins.
            order: Order with res_pos and cus_pos intersections.

        Returns:
            list[tuple[int, int]]: nodes after ``node`` ending at the customer.
        """
        occupied = self._occupied_by_others()
        leg_to_merchant = self._planner.find_path(node, order.res_pos, occupied)
        leg_to_customer = self._planner.find_path(order.res_pos, order.cus_pos, occupied)
        return leg_to_merchant + leg_to_customer

    def _legs(self, start, order):
        """Return the points this rider must visit to serve the order's pickup and delivery.

        Off-street positions first travel along one axis to a street, then to
        an intersection, choosing whichever option gives the shorter trip.

        Args:
            start: (x, y) current or planning position.
            order: Order with res_pos and cus_pos intersections.

        Returns:
            list[tuple[int, int]]: points to visit in order, ending at the customer.

        Raises:
            RuntimeError: if no route can be planned.
        """
        step = settings.INTERSECTION_STEP
        x, y = start
        if self._planner.is_intersection(x, y):
            return self._route_from_node(start, order)

        best = None
        if x % step == 0 or y % step == 0:
            # On a street segment: drive to either end of the segment.
            if x % step == 0:
                low = (x, (y // step) * step)
                high = (x, low[1] + step)
            else:
                low = ((x // step) * step, y)
                high = (low[0] + step, y)
            options = [[end] + self._route_from_node(end, order) for end in (low, high)
                       if self._planner.is_intersection(*end)]
        else:
            # Inside a block: first step along one axis onto a street.
            options = []
            for street in (
                (x, (y // step) * step),
                (x, (y // step) * step + step),
                ((x // step) * step, y),
                ((x // step) * step + step, y),
            ):
                if not self._planner.in_bounds(*street):
                    continue
                try:
                    options.append([street] + self._legs(street, order))
                except (ValueError, RuntimeError):
                    continue

        for nodes in options:
            total = self._planner.route_distance(start, nodes)
            if best is None or total < best[0]:
                best = (total, nodes)
        if best is None:
            raise RuntimeError("rider #%d cannot reach a street from (%d,%d)" % (self.rider_id, x, y))
        return best[1]

    def preview_route(self, order):
        """Plan the route for ``order`` without changing the rider.

        Args:
            order: Order to preview.

        Returns:
            tuple: (start, nodes, distance) where start is the planning origin,
            nodes the points to visit, and distance the planned length.
        """
        start = self.free_point()
        nodes = self._legs(start, order)
        distance = self._planner.route_distance(start, nodes)
        return start, nodes, distance

    def refresh_state(self):
        """Derive the state enum from the pending stops.

        No stops means idle. Otherwise the state follows the next stop:
        a pickup means picking up, a dropoff means delivering.
        """
        if not self.stops:
            self.state = STATE_IDLE
        elif self.stops[0]["kind"] == KIND_PICKUP:
            self.state = STATE_PICKING_UP
        else:
            self.state = STATE_DELIVERING

    def move(self):
        """Advance the rider by one tick (``speed`` distance units).

        Newly assigned orders are accepted first (idle to picking up, with an
        "accepted_order" log entry). Movement is axis-aligned. Arriving at a
        restaurant or customer triggers the state transition and its log entry
        during the same tick. Riders without work do not move.
        """
        self._accept_pending()
        self._process_stops()
        remaining = self.speed
        while remaining > 0 and self.route:
            target_x, target_y = self.route[0]
            gap = abs(target_x - self.x) + abs(target_y - self.y)
            if gap <= remaining:
                self._advance(target_x - self.x, target_y - self.y)
                self.route.pop(0)
                remaining -= gap
                self._process_stops()
            else:
                if target_x != self.x:
                    self._advance(remaining if target_x > self.x else -remaining, 0)
                else:
                    self._advance(0, remaining if target_y > self.y else -remaining)
                remaining = 0
        self._update_special_case()

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider.

        Returns:
            dict
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [o.id for o in self.orders],
            "route": [list(n) for n in self.route],
            "distance_travelled": self.distance_travelled,
            "log": self.log,
        }

    def _accept_pending(self):
        """Accept every assigned order not yet planned into the route."""
        for order in list(self.orders):
            if order.id in self._accepted or order.status == ORDER_COMPLETED:
                continue
            anchor = self.route[-1] if self.route else (self.x, self.y)
            try:
                nodes = self._legs(anchor, order)
            except (ValueError, RuntimeError) as exc:
                logger.error("rider #%d cannot accept order %d: %s", self.rider_id, order.id, exc)
                self.orders.remove(order)
                continue
            self._accepted.add(order.id)
            self.route.extend(nodes)
            self.stops.append({"node": tuple(order.res_pos), "kind": KIND_PICKUP, "order": order})
            self.stops.append({"node": tuple(order.cus_pos), "kind": KIND_DROPOFF, "order": order})
            if order.rider_id is None:
                order.rider_id = self.rider_id
            if order.status == "created":
                order.status = ORDER_PICKING_UP
            self.refresh_state()
            self.log_event("accepted_order", order.id)

    def _advance(self, dx, dy):
        """Move by an axis-aligned offset and accumulate distance."""
        self.x += dx
        self.y += dy
        self.distance_travelled += abs(dx) + abs(dy)

    def _process_stops(self):
        """Perform every pending stop located at the current position."""
        while self.stops and (self.x, self.y) == tuple(self.stops[0]["node"]):
            stop = self.stops.pop(0)
            order = stop["order"]
            if stop["kind"] == KIND_PICKUP:
                order.mark_picked_up()
                self.refresh_state()
                self.log_event("arrived_at_merchant", order.id)
            else:
                order.mark_delivered()
                if order in self.orders:
                    self.orders.remove(order)
                self.refresh_state()
                globalvar.set_value("funds", globalvar.get_value("funds", 0) + settings.DELIVERY_FEE)
                self.log_event("delivered_to_customer", order.id)

    def _update_special_case(self):
        """Set ``special_case`` when the remaining route is one straight line."""
        if not self.route:
            self.special_case = False
            return
        same_column = all(node[0] == self.route[0][0] for node in self.route)
        same_row = all(node[1] == self.route[0][1] for node in self.route)
        self.special_case = same_column or same_row

    def _occupied_by_others(self):
        """Return intersections currently occupied by other riders."""
        occupied = set()
        for other in globalvar.get_value("riders") or []:
            if other is not self and self._planner.is_intersection(other.x, other.y):
                occupied.add((other.x, other.y))
        return occupied
