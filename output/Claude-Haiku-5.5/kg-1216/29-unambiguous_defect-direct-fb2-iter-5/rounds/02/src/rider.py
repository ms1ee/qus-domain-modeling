"""Rider model: state machine, movement and event log.

Rider states:
    0 (IDLE)        -- available for new orders
    1 (PICKING_UP)  -- travelling to the restaurant
    2 (DELIVERING)  -- travelling to the customer

Orders are assigned by appending them to ``rider.orders``. The first order in
the list is the active one; the rider accepts it on the next tick in which it
is idle.
"""

import logging
from collections import deque

import globalvar
from config import MAP_SIZE, SETTINGS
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


def _spawn_point(rider_id):
    """Return a deterministic road point for a new rider.

    Spawn points lie on a vertical street (x is a multiple of 100) at a
    mid-block height (y = 50 + 100k). They are neither restaurant/customer
    locations (both coordinates at integer hundreds) nor cell centers, so
    every spawn point is a plain road point.

    Args:
        rider_id (int): Rider identifier.

    Returns:
        tuple[int, int]: Road coordinates for the rider.
    """
    points = [
        (ix * 100, iy * 100 + 50)
        for iy in range(MAP_SIZE // 100)
        for ix in range(MAP_SIZE // 100 + 1)
    ]
    return points[(int(rider_id) - 1) % len(points)]


class Rider:
    """A delivery rider moving on the street grid.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current X coordinate.
        y (int): Current Y coordinate.
        speed (int): Units travelled per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Assigned orders; index 0 is active.
        special_case (bool): True while off-street (final leg into a cell).
        path (deque[tuple[int, int]]): Remaining waypoints.
        log (list[dict]): Event history with keys including "event" and
            "order_id".
    """

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider on a street with a reasonable default speed.

        Args:
            rider_id (int): Unique identifier.
            x (int, optional): Initial X coordinate (must be on a street).
            y (int, optional): Initial Y coordinate (must be on a street).
            speed (int, optional): Units per tick; defaults to the configured
                rider speed.
        """
        if x is None or y is None:
            x, y = _spawn_point(rider_id)
        if speed is None:
            speed = SETTINGS["rider_speed"]
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = IDLE
        self.orders = []
        self.special_case = not PathPlanner.is_road(self.x, self.y)
        self.path = deque()
        self.log = []
        self._record("spawn", None)

    @property
    def position(self):
        """Current position as a tuple.

        Returns:
            tuple[int, int]: (x, y).
        """
        return self.x, self.y

    def _record(self, event, order_id):
        """Append an entry to the rider's event log.

        Args:
            event (str): Event name.
            order_id (int | None): Related order identifier.
        """
        self.log.append({
            "time": globalvar.current_time(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def move(self):
        """Advance the rider by one tick.

        Handles idle → picking up (order acceptance), movement along the
        planned route, picking up → delivering on arrival at the restaurant,
        and delivering → idle on completion of the delivery.
        """
        now = globalvar.current_time()
        if self.state == IDLE:
            if not self.orders:
                return
            self._accept_order(now)

        self._travel()

        while not self.path and self.state != IDLE:
            if self.state == PICKING_UP:
                self._arrive_at_merchant(now)
            else:
                self._deliver(now)

    def _accept_order(self, now):
        """Accept the first queued order and plan the route to the restaurant.

        Args:
            now (int): Current tick.
        """
        order = self.orders[0]
        order.mark_picking_up(now)
        self.state = PICKING_UP
        self.path = deque(PathPlanner.plan(self.position, order.res_pos))
        self._record("accepted_order", order.id)

    def _travel(self):
        """Consume up to ``speed`` waypoints from the current path."""
        steps = min(self.speed, len(self.path))
        for _ in range(steps):
            self.x, self.y = self.path.popleft()
        if steps:
            self.special_case = not PathPlanner.is_road(self.x, self.y)

    def _arrive_at_merchant(self, now):
        """Handle arrival at the restaurant and plan the delivery route.

        Args:
            now (int): Current tick.
        """
        order = self.orders[0]
        order.mark_picked_up(now)
        self.state = DELIVERING
        self.path = deque(PathPlanner.plan(self.position, order.cus_pos))
        self._record("arrived_at_merchant", order.id)

    def _deliver(self, now):
        """Complete the active delivery, release the rider and pay the fee.

        Args:
            now (int): Current tick.
        """
        order = self.orders.pop(0)
        order.complete(now)
        funds = globalvar.get_value("funds")
        globalvar.set_value("funds", funds + SETTINGS["delivery_fee"])
        self.state = IDLE
        self.path = deque()
        self.special_case = not PathPlanner.is_road(self.x, self.y)
        self._record("delivered_to_customer", order.id)
        logger.info("Rider %d delivered order %d", self.rider_id, order.id)

    def reset_route(self):
        """Recover a consistent state after an unexpected error.

        Clears the route and re-plans toward the current target when orders
        remain; otherwise returns the rider to idle.
        """
        self.path = deque()
        if not self.orders:
            self.state = IDLE
            return
        order = self.orders[0]
        if self.state == DELIVERING:
            target = order.cus_pos
        else:
            self.state = PICKING_UP
            target = order.res_pos
        self.path = deque(PathPlanner.plan(self.position, target))

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider.

        Returns:
            dict: Rider fields, including order IDs and the event log.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "order_ids": [order.id for order in self.orders],
            "special_case": self.special_case,
            "log": list(self.log),
        }
