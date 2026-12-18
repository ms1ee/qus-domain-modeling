"""Rider model: state machine, grid movement and event logging.

Riders move along the street network produced by :class:`PathPlanner`.
Calling :meth:`Rider.move` advances a rider by one tick (``speed`` units),
processes state transitions caused by reaching a restaurant or customer, and
appends matching entries to :attr:`Rider.log`.

Rider states:

* 0 - idle
* 1 - picking up (travelling to the restaurant)
* 2 - delivering (travelling to the customer)
"""

import logging

import globalvar
from path_planner import PathPlanner, path_length

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

DEFAULT_SPEED = 20
SPAWN_X = 400
SPAWN_Y = 400

_planner = PathPlanner()


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: Every order ever assigned, including completed history.
        special_case: True while the rider is stationary at a stop.
        path: Remaining waypoints of the current leg.
        target: Current destination point, or None when idle.
        distance_traveled: Total distance moved so far.
        log: Chronological list of event dictionaries with keys
            ``time``, ``event``, ``order_id``, ``rider_id``, ``x``, ``y``
            and ``state``.
    """

    def __init__(self, rider_id, x=SPAWN_X, y=SPAWN_Y, speed=DEFAULT_SPEED):
        """Create a rider on a road intersection.

        Args:
            rider_id: Unique identifier.
            x: Initial X coordinate; must be an intersection.
            y: Initial Y coordinate; must be an intersection.
            speed: Movement speed in units per tick.

        Raises:
            ValueError: If the spawn point is not an intersection.
        """
        if not PathPlanner.is_intersection(x, y):
            raise ValueError(
                f"Rider must spawn on a road intersection, got ({x}, {y})"
            )
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.target = None
        self.distance_traveled = 0
        self.log = []
        self._record("spawn", None)

    @property
    def position(self) -> tuple:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    def active_orders(self) -> list:
        """Return orders that have not been delivered yet, in FIFO order.

        Returns:
            List of :class:`order_model.Order` objects.
        """
        return [order for order in self.orders if order.status != "completed"]

    def has_active_orders(self) -> bool:
        """Return True if the rider has at least one undelivered order."""
        return any(order.status != "completed" for order in self.orders)

    def distance_to(self, point) -> float:
        """Return the Euclidean distance from the rider to ``point``.

        Args:
            point: Target ``(x, y)`` pair.

        Returns:
            Straight-line distance in map units.
        """
        return ((self.x - point[0]) ** 2 + (self.y - point[1]) ** 2) ** 0.5

    def projected_route(self, order) -> list:
        """Estimate the route the rider would follow to serve ``order``.

        The route starts at the rider's position, follows its current queued
        leg, then goes to the restaurant and on to the customer. Other queued
        orders are not included, so this is an estimate.

        Args:
            order: Order to project.

        Returns:
            Ordered list of points starting at the rider's position.
        """
        points = [self.position] + list(self.path)
        anchor = points[-1]
        points.extend(_planner.find_path(anchor, order.res_pos))
        anchor = points[-1]
        points.extend(_planner.find_path(anchor, order.cus_pos))
        return points

    def move(self) -> None:
        """Advance the rider by one simulated tick.

        An idle rider with an active order starts picking up. A travelling
        rider moves up to ``speed`` units along its path. Arrivals at the
        restaurant or customer trigger state transitions and log entries.
        """
        now = self._now()
        if self.state == IDLE:
            if not self.has_active_orders():
                return
            self._begin_pickup()
        if self.state in (PICKING_UP, DELIVERING) and self.path:
            self._advance(self.speed)
            if self.path:
                self.special_case = False
        self._process_arrivals(now)

    def _now(self) -> int:
        """Return the current simulated tick from the global store."""
        return globalvar.get_value("time")

    def _record(self, event: str, order_id) -> None:
        """Append an event entry to the rider's log.

        Args:
            event: Event name such as ``accepted_order``.
            order_id: Related order id, or None.
        """
        entry = {
            "time": self._now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %s %s order=%s", self.rider_id, event, order_id)

    def _begin_pickup(self) -> None:
        """Switch to picking up and plan the route to the next restaurant."""
        order = self.active_orders()[0]
        self.state = PICKING_UP
        order.status = "picking_up"
        self.target = order.res_pos
        self.path = _planner.find_path(self.position, self.target)
        self._record("accepted_order", order.id)

    def _advance(self, budget: int) -> int:
        """Move along the current path by up to ``budget`` units.

        Args:
            budget: Maximum distance to travel this tick.

        Returns:
            Distance actually travelled.
        """
        moved = 0
        while budget > 0 and self.path:
            next_x, next_y = self.path[0]
            dx = next_x - self.x
            dy = next_y - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = next_x, next_y
                self.path.pop(0)
                budget -= dist
                moved += dist
            else:
                if dx != 0:
                    step = min(budget, abs(dx))
                    self.x += step if dx > 0 else -step
                else:
                    step = min(budget, abs(dy))
                    self.y += step if dy > 0 else -step
                moved += budget
                budget = 0
        self.distance_traveled += moved
        return moved

    def _process_arrivals(self, now: int) -> None:
        """Apply state transitions for every arrival at the current point.

        Loops so that zero-length legs (for example a restaurant at the
        rider's current position) are handled in the same tick.

        Args:
            now: Current simulated tick.
        """
        while self.state in (PICKING_UP, DELIVERING):
            if self.path or self.position != self.target:
                return
            active = self.active_orders()
            if not active:
                self.state = IDLE
                self.target = None
                self.path = []
                return
            order = active[0]
            if self.state == PICKING_UP:
                order.mark_picked_up(now)
                self.state = DELIVERING
                self.target = order.cus_pos
                self.path = _planner.find_path(self.position, self.target)
                self.special_case = True
                self._record("arrived_at_merchant", order.id)
            else:
                order.complete(now)
                self.special_case = False
                self._record("delivered_to_customer", order.id)
                self.target = None
                self.path = []
                if self.has_active_orders():
                    self._begin_pickup()
                else:
                    self.state = IDLE

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
            f"state={STATE_NAMES[self.state]})"
        )
