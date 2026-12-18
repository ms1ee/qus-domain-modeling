"""Rider model: state transitions, movement along streets and event logging.

Rider states:
    0 (IDLE): available for new orders.
    1 (PICKING_UP): travelling to the restaurant of the current order.
    2 (DELIVERING): travelling to the customer of the current order.

Riders move independently and may share street segments. They never block one
another, so no circular waiting can occur, which avoids deadlocks. Every
movement is recomputed from the rider's own state, so a stalled rider is
recovered on the next tick.
"""

import logging

from globalvar import get_value
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
DEFAULT_SPEED = 10
DEFAULT_X = 400
DEFAULT_Y = 400


class Rider:
    """A delivery rider that moves across the street grid.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: Current status enum (0 idle, 1 picking up, 2 delivering).
        orders: List of assigned orders; the first element is the active order.
        special_case: True when the rider is in the same row or column as its
            current target (straight-line movement).
        path: Remaining waypoints to the current target.
        log: List of event dictionaries with keys "event" and "order_id".
        distance_traveled: Total units travelled.
        completed_count: Number of orders delivered.
    """

    def __init__(self, rider_id, x=DEFAULT_X, y=DEFAULT_Y, speed=DEFAULT_SPEED):
        """Create a rider in the idle state and log its spawn event.

        Args:
            rider_id: Unique rider identifier.
            x: Starting x coordinate (defaults to the map centre, 400).
            y: Starting y coordinate (defaults to the map centre, 400).
            speed: Movement speed in units per tick (defaults to 10).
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
        self.distance_traveled = 0
        self.completed_count = 0
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current position as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Return a readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self):
        """Return the active order, or None if the rider has no orders."""
        return self.orders[0] if self.orders else None

    def _record(self, event, order_id):
        """Append an event entry to the rider's log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": get_value("tick", 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _plan_to(self, goal):
        """Compute the path to a goal and set the special-case flag."""
        self.path = PathPlanner.plan((self.x, self.y), goal)
        self.special_case = self.x == goal[0] or self.y == goal[1]

    def _start_pickup(self):
        """Transition from idle to picking up for the first queued order."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.status = "picking_up"
        self._record("accepted_order", order.id)
        self._plan_to(order.res_pos)
        logger.info("Rider %d accepted order %d", self.rider_id, order.id)

    def _arrive(self):
        """Handle arrival at the current target (restaurant or customer)."""
        order = self.orders[0]
        if self.state == PICKING_UP:
            self._record("arrived_at_merchant", order.id)
            self.state = DELIVERING
            order.status = "delivering"
            self._plan_to(order.cus_pos)
        elif self.state == DELIVERING:
            order.complete(get_value("tick", 0))
            self._record("delivered_to_customer", order.id)
            self.orders.pop(0)
            self.completed_count += 1
            self.state = IDLE
            self.path = []
            if self.orders:
                self._start_pickup()

    def _advance(self, budget):
        """Spend up to ``budget`` units of movement along the current path.

        Waypoints are reached in order. A partial move towards a waypoint
        travels along the x axis first and then along the y axis, so an
        off-street start position is handled correctly.
        """
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.distance_traveled += dist
                budget -= dist
                self.x, self.y = tx, ty
                self.path.pop(0)
            else:
                move_x = min(abs(dx), budget)
                if dx < 0:
                    move_x = -move_x
                remaining = budget - abs(move_x)
                move_y = min(abs(dy), remaining)
                if dy < 0:
                    move_y = -move_y
                self.x += move_x
                self.y += move_y
                self.distance_traveled += budget
                budget = 0

    def move(self):
        """Advance the rider by one tick.

        Handles idle-to-picking-up transitions when orders are assigned,
        moves the rider up to ``speed`` units along the street network, and
        processes arrivals at the restaurant and at the customer.
        """
        if self.state == IDLE:
            if not self.orders:
                return
            self._start_pickup()
        elif not self.orders:
            logger.warning("Rider %d was busy without orders; resetting to idle",
                           self.rider_id)
            self.state = IDLE
            self.path = []
            return

        if self.path:
            self._advance(self.speed)

        while self.orders and self.state != IDLE and not self.path:
            self._arrive()

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider.

        Returns:
            Dictionary with the rider attributes and its event log.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "completed_count": self.completed_count,
            "distance_traveled": self.distance_traveled,
            "log": list(self.log),
        }
