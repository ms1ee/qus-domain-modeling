"""Rider model: state machine, street movement and event log."""

import logging

import config
import globalvar
from path_planner import PathPlanner, is_straight, manhattan

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


def _road_spawn_points():
    """Return street points that are not restaurant/customer locations.

    Points at integer hundreds on both axes are restaurant/customer
    locations. Riders therefore start at midpoints of street segments,
    where exactly one coordinate lies on a grid line (a road).
    """
    step = config.INTERSECTION_STEP
    half = step // 2
    cells = config.GRID_CELLS
    points = []
    # Midpoints of horizontal streets: y on a grid line, x at a cell centre.
    for j in range(cells + 1):
        for i in range(cells):
            points.append((i * step + half, j * step))
    # Midpoints of vertical streets: x on a grid line, y at a cell centre.
    for i in range(cells + 1):
        for j in range(cells):
            points.append((i * step, j * step + half))
    return points


def _set_order_status(order, status, when):
    """Update an order's status if it supports the update API."""
    updater = getattr(order, "update_status", None)
    if callable(updater):
        updater(status, when)
    else:
        order.status = status


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique non-negative integer identifier.
        x, y: Current integer position on the street grid.
        speed: Movement budget in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first one is the active order.
        special_case: True while the current leg is a straight
            (directly above/below/beside) move.
        path: Pending waypoints of the current leg sequence.
        log: List of event dictionaries. Each has the keys ``event``,
            ``order_id``, ``time``, ``rider_id``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id):
        """Create a rider placed on a street.

        Args:
            rider_id: Integer identifier (0 or greater).

        Raises:
            ValueError: If *rider_id* is not a non-negative integer.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) or rider_id < 0:
            raise ValueError("rider_id must be a non-negative integer")
        self.rider_id = rider_id
        spots = _road_spawn_points()
        self.x, self.y = spots[(rider_id * 13) % len(spots)]
        self.speed = config.RIDER_BASE_SPEED + config.RIDER_SPEED_STEP * (rider_id % 3)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.log = []
        self._planner = PathPlanner(prefer_horizontal=(rider_id % 2 == 0))
        self._record("spawn", None)
        logger.debug("rider %d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    @property
    def position(self):
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def distance_to(self, point):
        """Return the street (Manhattan) distance from the rider to *point*."""
        return manhattan(self.position, point)

    def move(self):
        """Advance the rider by one tick.

        Performs at most one movement budget of ``speed`` units along the
        current route, and applies state transitions when a checkpoint
        (restaurant or customer) is reached:

        * idle with an assigned order -> picking up (``accepted_order``)
        * picking up at restaurant     -> delivering (``arrived_at_merchant``)
        * delivering at customer       -> idle (``delivered_to_customer``)
        """
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._accept_order(self.orders[0])
        if self.path:
            self._advance()
        if not self.path:
            self._reach_checkpoint()

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [getattr(order, "id", None) for order in self.orders],
            "special_case": self.special_case,
        }

    def _now(self):
        """Return the current simulated tick."""
        value = globalvar.get_value("time", 0)
        return value if isinstance(value, int) else 0

    def _record(self, event, order_id):
        """Append an event entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _credit(self, amount):
        """Add *amount* to the system funds."""
        funds = globalvar.get_value("funds", 0) or 0
        globalvar.set_value("funds", funds + amount)

    def _accept_order(self, order):
        """Switch to picking up and plan the route to the restaurant."""
        self.state = STATE_PICKING_UP
        _set_order_status(order, "picking_up", self._now())
        self.path = self._planner.plan(self.position, order.res_pos)
        self.special_case = is_straight(self.position, order.res_pos)
        self._record("accepted_order", getattr(order, "id", None))
        logger.info("rider %d accepted order %s", self.rider_id, getattr(order, "id", None))

    def _advance(self):
        """Spend the tick's movement budget along the pending path."""
        remaining = self.speed
        while remaining > 0 and self.path:
            tx, ty = self.path[0]
            dx, dy = tx - self.x, ty - self.y
            dist = abs(dx) + abs(dy)
            if dist <= remaining:
                self.x, self.y = tx, ty
                remaining -= dist
                self.path.pop(0)
            else:
                if dx != 0:
                    sign = 1 if dx > 0 else -1
                    self.x += sign * min(abs(dx), remaining)
                else:
                    sign = 1 if dy > 0 else -1
                    self.y += sign * min(abs(dy), remaining)
                remaining = 0

    def _reach_checkpoint(self):
        """Apply the state transition for the checkpoint just reached."""
        if self.state == STATE_PICKING_UP and self.orders:
            order = self.orders[0]
            now = self._now()
            _set_order_status(order, "delivering", now)
            self.state = STATE_DELIVERING
            self.path = self._planner.plan(self.position, order.cus_pos)
            self.special_case = is_straight(self.position, order.cus_pos)
            self._record("arrived_at_merchant", getattr(order, "id", None))
            logger.info("rider %d picked up order %s", self.rider_id, getattr(order, "id", None))
        elif self.state == STATE_DELIVERING and self.orders:
            order = self.orders.pop(0)
            _set_order_status(order, "completed", self._now())
            self._record("delivered_to_customer", getattr(order, "id", None))
            self._credit(config.DELIVERY_FEE)
            self.state = STATE_IDLE
            self.path = []
            self.special_case = False
            logger.info("rider %d delivered order %s", self.rider_id, getattr(order, "id", None))
