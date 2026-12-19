"""Rider model: state machine, movement along planned routes, and event log."""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

# PRD 2.1: a newly created rider is initialised with only its ID (supplied by
# the caller) and an idle status. Position and speed therefore start at the
# neutral values: origin position and zero speed. The system assigns the
# configured operating speed when it recruits a rider.
ORIGIN = (0, 0)
DEFAULT_SPEED = 0


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current integer coordinates.
        speed: Movement budget in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while moving in a straight line to an aligned target.
        log: List of event dictionaries with keys "event" and "order_id"
            (plus "time", "x", "y", "state", "rider_id").
    """

    _planner = PathPlanner()

    def __init__(self, rider_id, speed=DEFAULT_SPEED, x=ORIGIN[0], y=ORIGIN[1]):
        """Create a rider in the idle state.

        Args:
            rider_id: Unique identifier.
            speed: Movement speed in units per tick (default 0).
            x: Initial X coordinate (default 0).
            y: Initial Y coordinate (default 0).
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.log = []
        self.distance_travelled = 0
        self._record("spawn", None)

    @property
    def position(self):
        """Current (x, y) position."""
        return (self.x, self.y)

    def move(self):
        """Advance the rider by one tick.

        Handles state transitions and their log entries:
        idle -> picking up when an order is accepted,
        picking up -> delivering on arrival at the merchant,
        delivering -> idle on delivery to the customer.
        """
        if self.state == IDLE:
            if not self.orders:
                return
            order = self.orders[0]
            self.state = PICKING_UP
            order.status = "picking_up"
            self._record("accepted_order", order.id)
            self._set_route(order.res_pos)

        self._advance()

        while self.orders and self.state != IDLE and not self.path:
            order = self.orders[0]
            if self.state == PICKING_UP:
                self.state = DELIVERING
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id)
                self._set_route(order.cus_pos)
            else:
                order.status = "completed"
                order.completion_time = globalvar.get_value("current_tick", 0)
                order.time_taken = order.completion_time - order.start_time
                self.orders.pop(0)
                self.state = IDLE
                self.path = []
                self.special_case = False
                self._record("delivered_to_customer", order.id)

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
            "log": list(self.log),
        }

    def _record(self, event, order_id):
        """Append an event entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": globalvar.get_value("current_tick", 0),
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "rider_id": self.rider_id,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s order=%s", self.rider_id, event, order_id)

    def _set_route(self, destination):
        """Plan a route from the current position to ``destination``."""
        riders = globalvar.get_value("riders", []) or []
        blocked = PathPlanner.occupied_nodes(riders, exclude=self)
        self.special_case = (
            self.position != tuple(destination)
            and (self.x == destination[0] or self.y == destination[1])
        )
        self.path = self._planner.plan(self.position, destination, blocked)

    def _advance(self):
        """Spend up to ``speed`` units of movement along the planned path.

        Movement is Manhattan: X is adjusted first, then Y, toward each waypoint.
        """
        budget = self.speed
        moved = 0
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx == 0 and dy == 0:
                self.path.pop(0)
                continue
            if dx:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
                budget -= step
                moved += step
            if dy and budget > 0:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
                budget -= step
                moved += step
            if (self.x, self.y) == (tx, ty):
                self.path.pop(0)

        if moved:
            self.distance_travelled += moved
            if self.orders:
                self.orders[0].distance += moved
