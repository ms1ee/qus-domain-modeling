"""Rider model: state machine, route following and event logging."""

import logging
import math
import random

import constants as C
import globalvar

logger = logging.getLogger("dispatch.rider")


def _planner():
    """Return the shared PathPlanner stored in the global variable store."""
    planner = globalvar.get_value("path_planner")
    if planner is None:
        raise RuntimeError(
            "path planner is not initialised; call system.init_system() first")
    return planner


def _now():
    """Return the current simulated tick."""
    return globalvar.get_value("simulated_time", 0)


def _riders():
    """Return the list of all riders."""
    return globalvar.get_value("riders", [])


def _manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _credit(amount):
    """Add ``amount`` to the system funds."""
    globalvar.set_value("funds", int(globalvar.get_value("funds", 0)) + amount)


class Rider:
    """A delivery rider that moves on the street network.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement speed in map units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True when the rider is aligned with its current target
            (directly above, below, left or right of it).
        route: Remaining waypoints (intersections) for the current leg.
        log: List of event dictionaries with keys ``event`` and ``order_id``
            (plus time and position details).
    """

    def __init__(self, rider_id):
        """Create a rider on a random road point.

        Args:
            rider_id: Unique integer identifier.
        """
        planner = _planner()
        self.rider_id = int(rider_id)
        self.x, self.y = planner.random_road_point()
        self.speed = random.randint(C.MIN_RIDER_SPEED, C.MAX_RIDER_SPEED)
        self.state = C.STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.log = []
        self.total_distance = 0
        self.blocked_ticks = 0
        self._record("spawn", None)

    @property
    def position(self):
        """Current position as a tuple."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Human-readable state name."""
        return C.STATE_NAMES.get(self.state, "unknown")

    def current_order(self):
        """Return the active order (``orders[0]``) or None."""
        return self.orders[0] if self.orders else None

    def target(self):
        """Return the current destination of the rider, or None if no order."""
        order = self.current_order()
        if order is None:
            return None
        if self.state == C.STATE_DELIVERING:
            return order.customer_pos
        return order.restaurant_pos

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        self.log.append({
            "time": _now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def plan_route(self):
        """Compute the route for the current leg of the active order."""
        target = self.target()
        if target is None:
            self.route = []
            self.special_case = False
            return
        self.route = _planner().plan_route(self.position, target)
        self.special_case = self.x == target[0] or self.y == target[1]

    def preview_route(self, order):
        """Preview the full pickup-then-delivery route for ``order``.

        The preview starts from the rider's current position and ignores any
        orders already queued on the rider.

        Args:
            order: Order to preview.

        Returns:
            Tuple ``(points, distance)`` where ``points`` is the list of
            waypoints (excluding the start) and ``distance`` the total length.
        """
        planner = _planner()
        points = []
        distance = 0
        position = self.position
        for goal in (order.restaurant_pos, order.customer_pos):
            legs = planner.plan_route(position, goal)
            previous = position
            for waypoint in legs:
                distance += _manhattan(previous, waypoint)
                previous = waypoint
            points.extend(legs)
            position = goal
        return points, distance

    def estimated_ticks(self, distance):
        """Return the number of ticks needed to cover ``distance``."""
        if distance <= 0:
            return 0
        return math.ceil(distance / self.speed)

    def move(self):
        """Advance the rider by one tick.

        Handles the state transitions Idle→Picking up, Picking up→Delivering
        and Delivering→Idle (or the next queued order), and logs each event.
        """
        order = self.current_order()
        if order is None:
            if self.state != C.STATE_IDLE:
                self.state = C.STATE_IDLE
            self.route = []
            self.blocked_ticks = 0
            return

        if self.state == C.STATE_IDLE:
            self.state = C.STATE_PICKING_UP
            self.route = []
            self._record("accepted_order", order.id)

        if not self.route:
            self.plan_route()
            if not self.route:
                self._arrive()
                return

        if self._is_blocked():
            return

        self._travel(self.speed)
        if not self.route:
            self._arrive()

    def _arrive(self):
        """Handle arrival at the current destination."""
        order = self.current_order()
        if order is None:
            self.state = C.STATE_IDLE
            self.route = []
            return

        if self.state == C.STATE_PICKING_UP:
            order.mark_picked_up()
            self.state = C.STATE_DELIVERING
            self.route = []
            self._record("arrived_at_merchant", order.id)
        elif self.state == C.STATE_DELIVERING:
            self.orders.pop(0)
            order.complete(_now())
            self.route = []
            self._record("delivered_to_customer", order.id)
            _credit(int(globalvar.get_value(
                "delivery_reward", C.DELIVERY_REWARD)))
            if self.orders:
                self.state = C.STATE_PICKING_UP
                self._record("accepted_order", self.orders[0].id)
            else:
                self.state = C.STATE_IDLE
        else:
            self.state = C.STATE_PICKING_UP
            self.route = []

    def _travel(self, steps):
        """Move along the route by up to ``steps`` units.

        Args:
            steps: Maximum distance to travel this tick.

        Returns:
            Distance actually travelled.
        """
        planner = _planner()
        order = self.current_order()
        remaining = steps
        while remaining > 0 and self.route:
            tx, ty = self.route[0]
            if self.position == (tx, ty):
                self.route.pop(0)
                continue
            if self.x != tx and self.y != ty:
                # Should not happen with street-based routes; recover by
                # replanning toward the final destination.
                logger.warning("rider %s off-street route; replanning",
                               self.rider_id)
                self.route = planner.plan_route(self.position, self.route[-1])
                continue
            nx, ny, moved = planner.step_toward(
                self.x, self.y, tx, ty, remaining)
            if moved == 0:
                break
            self.x, self.y = nx, ny
            remaining -= moved
            self.total_distance += moved
            if order is not None:
                order.add_distance(moved)
            if self.position == (tx, ty):
                self.route.pop(0)
        return steps - remaining

    def _is_blocked(self):
        """Return True if the rider must wait this tick to avoid a conflict.

        A rider only yields to riders with a *lower* id that are on duty. Since
        waiting only ever points from higher to lower ids, the wait-for graph
        is acyclic and deadlock is impossible. A rider also stops yielding
        after ``MAX_BLOCKED_TICKS`` to avoid livelock.
        """
        if not self.route:
            return False
        tx, ty = self.route[0]
        next_point = _planner().next_unit_point(self.x, self.y, tx, ty)
        conflict = False
        for other in _riders():
            if other is self or other.state == C.STATE_IDLE:
                continue
            if other.rider_id > self.rider_id:
                continue
            if other.position == next_point:
                conflict = True
                break
        if conflict:
            if self.blocked_ticks < C.MAX_BLOCKED_TICKS:
                self.blocked_ticks += 1
                return True
            logger.warning("rider %s forced through blocked point",
                           self.rider_id)
        self.blocked_ticks = 0
        return False

    def summary(self):
        """Return a dictionary describing the rider's current status."""
        return {
            "rider_id": self.rider_id,
            "position": self.position,
            "state": self.state_name,
            "speed": self.speed,
            "order_ids": [order.id for order in self.orders],
        }


def recruit_rider():
    """Recruit a new rider if funds and capacity allow.

    The recruitment cost is deducted from the system funds and the rider id
    counter is incremented.

    Returns:
        The new Rider, or None if recruitment is not possible.
    """
    riders = _riders()
    if len(riders) >= C.MAX_RIDERS:
        logger.info("rider limit %s reached; no recruitment", C.MAX_RIDERS)
        return None
    cost = int(globalvar.get_value("rider_recruitment_cost",
                                   C.RIDER_RECRUITMENT_COST))
    funds = int(globalvar.get_value("funds", 0))
    if funds < cost:
        logger.info("insufficient funds (%s < %s) to recruit", funds, cost)
        return None
    counter = int(globalvar.get_value("rider_id_counter", 0)) + 1
    rider = Rider(counter)
    globalvar.set_value("rider_id_counter", counter)
    globalvar.set_value("funds", funds - cost)
    riders.append(rider)
    logger.info("recruited rider %s (cost %s)", counter, cost)
    return rider
