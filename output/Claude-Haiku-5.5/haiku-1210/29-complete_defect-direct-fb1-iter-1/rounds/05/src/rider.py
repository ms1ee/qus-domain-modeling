"""Rider model: state machine, street movement and event logging.

State transitions:
    IDLE (0) -> PICKING_UP (1) when an order is assigned and accepted.
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant.
    DELIVERING (2) -> IDLE (0) on delivery to the customer.
If more orders are queued, the rider immediately accepts the next one.

Routes run along streets and finish at the grid cell centre of the target
location, as specified by the coordinate conversion rule.
"""

import logging

import config as config_module
import globalvar
import grid
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking_up",
    DELIVERING: "delivering",
}
SPAWN_X = 0
SPAWN_Y = 0


def _current_config():
    """Return the active configuration, falling back to defaults."""
    return globalvar.get_value("config") or config_module.DEFAULT_CONFIG


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current position in map units (0-800).
        speed: Movement in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active one.
        special_case: True when the current leg is a straight line.
        log: List of event dictionaries with keys ``event`` and
            ``order_id``.
        details: Parallel list of detailed entries with keys ``event``,
            ``order_id``, ``time``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id, x=SPAWN_X, y=SPAWN_Y, speed=None):
        """Create a rider at the given position.

        Args:
            rider_id: Unique identifier for the rider.
            x: Initial x coordinate (default: map origin intersection).
            y: Initial y coordinate.
            speed: Units per tick; defaults to the configured rider speed.

        Raises:
            ValueError: If ``speed`` is not positive.
        """
        if speed is None:
            speed = _current_config()["rider_speed"]
        if speed <= 0:
            raise ValueError("rider speed must be positive")
        self.rider_id = rider_id
        self.x = x
        self.y = y
        self.speed = int(speed)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.details = []
        self.waypoints = []
        self._planner = PathPlanner()
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    def current_order(self):
        """Return the active order, or None if the rider has no orders."""
        return self.orders[0] if self.orders else None

    def _now(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick") or 0

    def _record(self, event, order_id):
        """Append a status-change entry to the rider logs."""
        self.log.append({"event": event, "order_id": order_id})
        self.details.append({
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": STATE_NAMES[self.state],
        })
        logger.debug("Rider %s: %s (order %s)", self.rider_id, event,
                     order_id)

    def _plan_leg(self, access, center):
        """Plan the route from the current position to a grid cell centre.

        The route leaves a cell interior through its lower-left street
        corner, follows streets to the target cell's access corner, then
        enters the target cell with two axis-aligned moves to its centre.

        Args:
            access: Street intersection of the target cell.
            center: Cell centre point of the target location.
        """
        x, y = self.x, self.y
        points = []
        current = (x, y)
        if x % grid.CELL_SIZE and y % grid.CELL_SIZE:
            fx = (x // grid.CELL_SIZE) * grid.CELL_SIZE
            fy = (y // grid.CELL_SIZE) * grid.CELL_SIZE
            points.append((x, fy))
            points.append((fx, fy))
            current = (fx, fy)
        points.extend(self._planner.plan(current, access))
        points.append((access[0] + grid.CELL_SIZE // 2, access[1]))
        points.append((center[0], center[1]))

        route = []
        previous = (x, y)
        for point in points:
            if point != previous:
                route.append(point)
                previous = point
        self.waypoints = route
        self.special_case = bool(route) and (x == center[0]
                                             or y == center[1])

    def _advance_state(self, completed):
        """Process every state transition that is possible right now.

        Transitions happen whenever the rider has reached the end of its
        current leg. Completed orders are appended to ``completed``.
        """
        while not self.waypoints:
            order = self.current_order()
            if order is None:
                if self.state != IDLE:
                    self.state = IDLE
                    self.special_case = False
                return
            if self.state == IDLE:
                self.state = PICKING_UP
                order.status = "picking_up"
                self._record("accepted_order", order.id)
                self._plan_leg(order.res_access, order.res_center)
            elif self.state == PICKING_UP:
                order.pickup_time = self._now()
                self.state = DELIVERING
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id)
                self._plan_leg(order.cus_access, order.cus_center)
            else:
                order.complete(self._now())
                self.orders.pop(0)
                self.state = IDLE
                self.special_case = False
                self._record("delivered_to_customer", order.id)
                completed.append(order)

    def _travel(self, budget):
        """Move along the next waypoint using at most ``budget`` units.

        Returns:
            The remaining movement budget for this tick.
        """
        target_x, target_y = self.waypoints[0]
        dx = target_x - self.x
        dy = target_y - self.y
        if dx == 0 and dy == 0:
            self.waypoints.pop(0)
            return budget
        if dx != 0:
            step = min(budget, abs(dx))
            self.x += step if dx > 0 else -step
        else:
            step = min(budget, abs(dy))
            self.y += step if dy > 0 else -step
        order = self.current_order()
        if order is not None:
            order.distance += step
        if (self.x, self.y) == (target_x, target_y):
            self.waypoints.pop(0)
        return budget - step

    def move(self):
        """Advance the rider by one tick.

        Performs state transitions, log entries and movement.

        Returns:
            A list of orders completed during this tick (may be empty).
        """
        completed = []
        budget = self.speed
        self._advance_state(completed)
        while budget > 0 and self.waypoints:
            budget = self._travel(budget)
            self._advance_state(completed)
        return completed

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES[self.state],
            "order_ids": [order.id for order in self.orders],
            "special_case": self.special_case,
            "log": list(self.details),
        }
