"""Rider model: state machine, street movement and delivery logging."""

import logging
import math

import globalvar
from path_planner import PathPlanner, manhattan

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Reasonable speed in units per tick (a 100-unit block takes 10 ticks).
BASE_SPEEDS = (10,)
MAX_WAIT_TICKS = 2
MAX_LOG_ENTRIES = 5000
RESTAURANT = "restaurant"
CUSTOMER = "customer"


class Rider:
    """A delivery rider that moves along streets and serves orders in FIFO order.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (integers, on a street).
        position: Read-only (x, y) tuple of the current position.
        location: Alias of ``position``.
        speed: Movement in units per tick.
        state: IDLE (0), PICKING_UP (1) or DELIVERING (2).
        orders: Assigned orders; ``orders[0]`` is the one being served.
        special_case: True while the rider is yielding to another rider.
        waypoints: Remaining route as (x, y, label) triples.
        log: List of dict entries with keys "event" and "order_id" (plus
            time, position and state details).
    """

    def __init__(self, rider_id):
        """Create a rider placed on a road with a speed and idle state.

        Args:
            rider_id: Unique integer identifier.
        """
        planner = PathPlanner()
        self.rider_id = int(rider_id)
        self.x, self.y = planner.spawn_point(self.rider_id)
        self.speed = BASE_SPEEDS[(self.rider_id - 1) % len(BASE_SPEEDS)]
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.waypoints = []
        self.wait_ticks = 0
        self.log = []
        self._planner = planner
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Position accessors
    # ------------------------------------------------------------------
    @property
    def position(self):
        """Current (x, y) position as a tuple."""
        return (self.x, self.y)

    @property
    def location(self):
        """Alias of ``position``."""
        return (self.x, self.y)

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick.

        Handles the transitions Idle -> Picking Up (order accepted),
        Picking Up -> Delivering (restaurant reached) and
        Delivering -> Idle (customer served). Log entries are written here.
        """
        if self.state == IDLE and not self.orders:
            return
        if self.state == IDLE:
            self._start_order()
        elif not self.orders:
            self._set_idle()
            return
        if not self.waypoints:
            self._plan_current()
            if not self.waypoints:
                return

        budget = self.speed
        others = self._other_riders()
        while budget > 0 and self.waypoints:
            tx, ty, label = self.waypoints[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                self.waypoints.pop(0)
                if label is not None:
                    self._handle_stop(label)
                    return
                continue
            if dist <= budget:
                # Simple conflict avoidance: wait briefly if the target
                # intersection is occupied, then proceed (deadlock breaker).
                if self._is_occupied(tx, ty, others) and self.wait_ticks < MAX_WAIT_TICKS:
                    self.wait_ticks += 1
                    self.special_case = True
                    return
                self.wait_ticks = 0
                self.special_case = False
                self.x, self.y = tx, ty
                budget -= dist
                self.waypoints.pop(0)
                if label is not None:
                    self._handle_stop(label)
                    return
            else:
                self._advance_towards(dx, dy, budget)
                budget = 0

    def future_route(self):
        """Return every point the rider will visit for its pending work.

        Returns:
            list[tuple]: (x, y) points starting at the current position.
        """
        points = [(self.x, self.y)]
        points.extend((wx, wy) for wx, wy, _ in self.waypoints)
        start_index = 1 if self.waypoints else 0
        for order in self.orders[start_index:]:
            legs = self._planner.plan_route(
                points[-1],
                [(order.res_pos, RESTAURANT), (order.cus_pos, CUSTOMER)],
            )
            points.extend((x, y) for x, y, _ in legs)
        return points

    def estimated_ticks(self):
        """Return the estimated number of ticks needed to finish all work."""
        points = self.future_route()
        length = sum(manhattan(points[i], points[i + 1]) for i in range(len(points) - 1))
        if self.speed <= 0:
            return 0
        return int(math.ceil(length / self.speed))

    def recover_state(self):
        """Repair an inconsistent rider after an unexpected error."""
        self.orders = [o for o in self.orders if o.status != "completed"]
        self.waypoints = []
        self.wait_ticks = 0
        if self.orders:
            if self.state == IDLE:
                self.state = PICKING_UP
            self._plan_current()
        else:
            self._set_idle()
        logger.warning("Rider %s state recovered to %s", self.rider_id, self.state)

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

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _start_order(self):
        """Accept the first queued order and begin the pickup leg."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.status = "picking_up"
        self._record("accepted_order", order.id)
        self._plan_current()

    def _plan_current(self):
        """Plan the waypoint list for the order at the head of the queue."""
        if not self.orders:
            self.waypoints = []
            return
        order = self.orders[0]
        if self.state == DELIVERING:
            stops = [(order.cus_pos, CUSTOMER)]
        else:
            stops = [(order.res_pos, RESTAURANT), (order.cus_pos, CUSTOMER)]
        avoid = {(r.x, r.y) for r in self._other_riders()}
        self.waypoints = self._planner.plan_route((self.x, self.y), stops, avoid)

    def _handle_stop(self, label):
        """React to arriving at a restaurant or customer."""
        if not self.orders:
            return
        order = self.orders[0]
        if label == RESTAURANT:
            self.state = DELIVERING
            order.status = "delivering"
            self._record("arrived_at_merchant", order.id)
        elif label == CUSTOMER:
            self.orders.pop(0)
            order.complete(int(globalvar.get_value("tick", 0)))
            self._record("delivered_to_customer", order.id)
            self._set_idle()
            if self.orders:
                self._start_order()

    def _advance_towards(self, dx, dy, budget):
        """Move up to ``budget`` units along the axis-aligned segment."""
        if dx != 0:
            step = min(budget, abs(dx))
            self.x += step if dx > 0 else -step
        elif dy != 0:
            step = min(budget, abs(dy))
            self.y += step if dy > 0 else -step

    def _set_idle(self):
        """Return the rider to the idle state with no active route."""
        self.state = IDLE
        self.special_case = False
        self.waypoints = []
        self.wait_ticks = 0

    def _other_riders(self):
        """Return all riders except this one."""
        riders = globalvar.get_value("riders") or []
        return [r for r in riders if r is not self]

    @staticmethod
    def _is_occupied(x, y, others):
        """Return True if any rider in ``others`` is at (x, y)."""
        return any(r.x == x and r.y == y for r in others)

    def _record(self, event, order_id):
        """Append a status-change entry to the rider's log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": int(globalvar.get_value("tick", 0)),
            "x": self.x,
            "y": self.y,
            "rider_id": self.rider_id,
            "state": self.state,
        }
        self.log.append(entry)
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[:len(self.log) - MAX_LOG_ENTRIES]
