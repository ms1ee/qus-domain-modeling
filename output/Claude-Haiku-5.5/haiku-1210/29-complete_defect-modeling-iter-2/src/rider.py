"""Rider model: state transitions, movement and event logging.

A rider is either idle (0), picking up (1) or delivering (2). Orders are
assigned by appending them to ``rider.orders``; the rider then starts its
pickup-and-delivery route on its next call to :meth:`Rider.move`.
"""

from globalvar import get_value
from path_planner import PathPlanner

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

DEFAULT_SPEED = 10
START_X = 0
START_Y = 0

_planner = PathPlanner()


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current x coordinate.
        y (int): Current y coordinate.
        speed (int): Movement speed in units per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list): Assigned orders; ``orders[0]`` is the active order.
        special_case (bool): True while the rider is waiting for another rider.
        route (list): Remaining waypoints as (x, y, tag) tuples.
        trail (list): Positions visited for the current order.
        delivered_count (int): Number of completed deliveries.
        log (list): Dict entries with keys time, event, order_id and more.
    """

    def __init__(self, rider_id):
        """Create an idle rider at the starting hub.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = rider_id
        self.x = START_X
        self.y = START_Y
        self.speed = DEFAULT_SPEED
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.trail = [(self.x, self.y)]
        self.delivered_count = 0
        self.log = []
        self._record("spawn", None)

    @property
    def current_order(self):
        """Return the order currently being served, or None."""
        return self.orders[0] if self.orders else None

    @property
    def position(self):
        """Return the current (x, y) position."""
        return (self.x, self.y)

    def move(self):
        """Advance the rider by one tick.

        Handles the idle → picking up transition when an order is assigned,
        moves up to ``speed`` units along the route, and performs the
        picking up → delivering and delivering → idle transitions on arrival.
        Riders with a lower ID take priority when two riders would occupy
        the same point, which prevents deadlock.
        """
        if self.state == IDLE:
            if not self.orders:
                self.special_case = False
                return
            self._begin_pickup()

        steps = self.speed
        while steps > 0 and self.route:
            if self._at_target():
                self._arrive()
                continue
            next_x, next_y = self._next_step()
            if self._is_blocked(next_x, next_y):
                self.special_case = True
                return
            self.special_case = False
            self.x, self.y = next_x, next_y
            self.trail.append((self.x, self.y))
            steps -= 1
            if self._at_target():
                self._arrive()

    def to_dict(self):
        """Return a JSON-serializable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "order_ids": [order.id for order in self.orders],
            "special_case": self.special_case,
            "delivered_count": self.delivered_count,
        }

    def _begin_pickup(self):
        """Plan the route for the active order and enter the picking-up state."""
        order = self.orders[0]
        self.route = _planner.plan_order_route(
            (self.x, self.y), order.res_pos, order.cus_pos
        )
        order.distance = float(_planner.route_length((self.x, self.y), self.route))
        order.status = "picking_up"
        self.state = PICKING_UP
        self.trail = [(self.x, self.y)]
        self._record("accepted_order", order.id)

    def _arrive(self):
        """Process arrival at the first waypoint of the route."""
        _, _, tag = self.route.pop(0)
        if not self.orders:
            self.route = []
            self.state = IDLE
            return
        if tag == "merchant":
            order = self.orders[0]
            self.state = DELIVERING
            order.status = "delivering"
            self._record("arrived_at_merchant", order.id)
        elif tag == "customer":
            finished = self.orders.pop(0)
            finished.mark_completed(get_value("tick", 0))
            self.delivered_count += 1
            self._record("delivered_to_customer", finished.id)
            if self.orders:
                self._begin_pickup()
            else:
                self.route = []
                self.state = IDLE

    def _at_target(self):
        """Return True if the rider stands on the first waypoint."""
        if not self.route:
            return False
        target_x, target_y, _ = self.route[0]
        return self.x == target_x and self.y == target_y

    def _next_step(self):
        """Return the next unit step toward the first waypoint.

        Movement is horizontal first, then vertical, along the street grid.
        """
        target_x, target_y, _ = self.route[0]
        dx = target_x - self.x
        dy = target_y - self.y
        if dx:
            return (self.x + (1 if dx > 0 else -1), self.y)
        return (self.x, self.y + (1 if dy > 0 else -1))

    def _is_blocked(self, next_x, next_y):
        """Return True if a higher-priority moving rider occupies the target."""
        for other in get_value("riders", []) or []:
            if other is self:
                continue
            if (
                other.state != IDLE
                and other.rider_id < self.rider_id
                and other.x == next_x
                and other.y == next_y
            ):
                return True
        return False

    def _record(self, event, order_id):
        """Append a status-change record to the rider log."""
        self.log.append(
            {
                "time": get_value("tick", 0),
                "event": event,
                "order_id": order_id,
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )
