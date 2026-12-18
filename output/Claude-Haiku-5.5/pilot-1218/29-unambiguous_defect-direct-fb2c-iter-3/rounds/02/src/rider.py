"""Rider entity: state machine, street movement and event logging.

Rider states:
    0 (Idle)        - available, no active order.
    1 (Picking Up)  - driving to the restaurant.
    2 (Delivering)  - driving to the customer.

Events recorded in ``Rider.log``:
    "spawn", "accepted_order", "arrived_at_merchant",
    "delivered_to_customer".
"""

import logging
import random

import config
import globalvar
from order import record_completion
from path_planner import (PathPlanner, is_intersection, manhattan,
                          road_points, route_distance, to_grid_point)

logger = logging.getLogger("dispatch")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "Idle",
    STATE_PICKING_UP: "Picking Up",
    STATE_DELIVERING: "Delivering",
}

_planner = PathPlanner()


def _current_tick():
    """Return the current simulated tick."""
    return globalvar.get_value("tick") or 0


def _rider_registry():
    """Return the list of all riders in the system."""
    return globalvar.get_value("riders") or []


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current map coordinates (integers, 0-800).
        speed: Movement speed in map units per tick.
        state: Current state (0, 1 or 2).
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while the rider is yielding or forced through a
            blocked intersection.
        log: List of event dictionaries describing status changes.
        route: Remaining road points on the current leg.
        wait_ticks: Consecutive ticks spent yielding at an intersection.
        distance_travelled: Total map units moved by this rider.
    """

    def __init__(self, rider_id):
        """Create an idle rider on a free road point.

        The rider starts on a street away from location nodes (restaurants
        and customers), at a point with exactly one coordinate a multiple
        of 100.

        Args:
            rider_id: Unique identifier to assign.
        """
        self.rider_id = int(rider_id)
        occupied = {(r.x, r.y) for r in _rider_registry()}
        points = road_points()
        candidates = [p for p in points if p not in occupied] or points
        self.x, self.y = random.choice(candidates)
        self.speed = int(config.RIDER_SPEED)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.route = []
        self.wait_ticks = 0
        self.distance_travelled = 0
        self._log_event("spawn", None)

    @property
    def position(self):
        """Current position as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    @property
    def status_name(self):
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "Unknown")

    def is_available(self):
        """Return True if the rider can accept a new order."""
        return self.state == STATE_IDLE and not self.orders

    def plan_path(self, goal):
        """Return the route from the current position to ``goal``.

        The first element is the next point to reach (which may be a
        mid-block point when the rider is not on a location node). The
        returned list excludes the current position.

        Args:
            goal: Location node ``(x, y)``.

        Returns:
            list: Ordered road points ending at ``goal``.
        """
        return self._route_from(goal)

    def move(self):
        """Advance the rider by one tick.

        A single call performs any pending state transition (idle -> picking
        up, picking up -> delivering, delivering -> idle), moves the rider by
        at most ``speed`` units along the street route, and completes an
        arrival if the destination has been reached.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                self.reset_to_idle()
            return

        order = self.orders[0]
        if self.state == STATE_IDLE:
            self._accept(order)

        goal = self._goal(order)
        if not self.route and self.position != goal:
            self._plan_route(goal)
        if self.route:
            self._advance(order)
        if not self.route and self.position == goal:
            self._arrive(order)

    def reset_to_idle(self):
        """Return the rider to the idle state and clear the current route."""
        self.state = STATE_IDLE
        self.route = []
        self.wait_ticks = 0
        self.special_case = False

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "status": self.status_name,
            "special_case": self.special_case,
            "orders": [o.id for o in self.orders],
            "distance_travelled": self.distance_travelled,
            "log_entries": len(self.log),
        }

    # ----- internal helpers -------------------------------------------------

    def _goal(self, order):
        """Return the current destination for ``order`` based on state."""
        if self.state == STATE_PICKING_UP:
            return order.res_pos
        return order.cus_pos

    def _log_event(self, event, order_id):
        """Append a status-change record to ``self.log``."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _accept(self, order):
        """Transition from idle to picking up and plan the restaurant route."""
        self.state = STATE_PICKING_UP
        order.mark_accepted(_current_tick())
        self._log_event("accepted_order", order.id)
        self._plan_route(order.res_pos)

    def _arrive(self, order):
        """Handle arrival at the current leg's destination."""
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.mark_picked_up(_current_tick())
            self._log_event("arrived_at_merchant", order.id)
            self._plan_route(order.cus_pos)
        elif self.state == STATE_DELIVERING:
            self.orders.pop(0)
            order.mark_completed(_current_tick())
            self._log_event("delivered_to_customer", order.id)
            self.reset_to_idle()
            record_completion(order)

    def _plan_route(self, goal):
        """Compute a street route from the current position to ``goal``."""
        self.route = self._route_from(goal)

    def _route_from(self, goal):
        """Build the route from the current position to ``goal``.

        If the rider is on a location node, the planner is used directly.
        If it is mid-block, both endpoints of its street segment are tried
        and the cheaper overall route is chosen.
        """
        occupied = self._occupied_positions()
        if is_intersection(self.x, self.y):
            return _planner.plan(self.position, goal, occupied)

        best = None
        for end in self._segment_endpoints():
            path = _planner.plan(end, goal, occupied)
            cost = manhattan(self.position, end) + route_distance([end] + path)
            if best is None or cost < best[0]:
                best = (cost, [end] + path)
        return best[1]

    def _segment_endpoints(self):
        """Return the location nodes bounding the rider's current street."""
        step = config.CELL_SIZE
        limit = config.MAP_SIZE
        x, y = self.x, self.y
        if x % step == 0:
            low = y - y % step
            return [(x, low), (x, min(low + step, limit))]
        if y % step == 0:
            low = x - x % step
            return [(low, y), (min(low + step, limit), y)]
        return [to_grid_point(x, y)]

    def _occupied_positions(self):
        """Return the positions of all other riders."""
        return {(r.x, r.y) for r in _rider_registry() if r is not self}

    def _blocked_at(self, node):
        """Return True if another stationary rider occupies ``node``.

        Only riders that are actively serving an order and currently have no
        route (i.e. they are stopped at a restaurant or customer) block.
        """
        for other in _rider_registry():
            if other is self:
                continue
            if ((other.x, other.y) == node and other.state != STATE_IDLE
                    and not other.route):
                return True
        return False

    def _advance(self, order):
        """Move toward the next route point by at most ``speed`` units.

        Movement is strictly axis-aligned along the street. If the next node
        is occupied by a stationary rider, the rider yields for up to
        ``WAIT_LIMIT`` ticks and then proceeds to avoid deadlock.
        """
        tx, ty = self.route[0]
        dx = tx - self.x
        dy = ty - self.y
        remaining = abs(dx) + abs(dy)
        if remaining == 0:
            self.route.pop(0)
            return

        forced = False
        if remaining <= self.speed and self._blocked_at((tx, ty)):
            if self.wait_ticks < config.WAIT_LIMIT:
                self.wait_ticks += 1
                self.special_case = True
                return
            forced = True
            logger.warning("Rider %s forced through blocked node %s",
                           self.rider_id, (tx, ty))

        budget = min(self.speed, remaining)
        if dx != 0:
            step = min(budget, abs(dx))
            self.x += step if dx > 0 else -step
        else:
            step = min(budget, abs(dy))
            self.y += step if dy > 0 else -step

        self.distance_travelled += step
        order.distance += step
        self.wait_ticks = 0
        self.special_case = forced
        if (self.x, self.y) == (tx, ty):
            self.route.pop(0)
