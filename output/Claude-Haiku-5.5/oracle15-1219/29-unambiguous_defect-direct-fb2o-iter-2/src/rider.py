"""Rider model: street movement, state transitions and event log."""

import logging
import random

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2


def _spawn_point(rng=random):
    """Return a suitable starting location on a road.

    The point is a road intersection strictly inside the map (coordinates
    100..700, multiples of 100), so it lies on two streets and is never on
    the map boundary.

    Args:
        rng: Random number generator (defaults to the random module).

    Returns:
        Tuple ``(x, y)`` of integers.
    """
    steps = config.MAP_SIZE // config.CELL_SIZE  # 8
    cell = config.CELL_SIZE
    return (rng.randint(1, steps - 1) * cell,
            rng.randint(1, steps - 1) * cell)


class Rider:
    """A delivery rider that moves along streets and serves orders in FIFO order.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current position (integers, on a road).
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; ``orders[0]`` is the one being served.
        special_case: True while moving straight toward a target that is
            directly above/below (same column or row).
        path: Remaining waypoints of the current leg.
        log: List of event dicts with keys ``event`` and ``order_id``
            (plus ``time``, ``rider_id``, ``x``, ``y``, ``state``).
    """

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider.

        Args:
            rider_id: Unique identifier supplied by the system manager.
            x: Optional starting x (must be on a road).
            y: Optional starting y (must be on a road).
            speed: Optional speed; the configured default when None.

        Raises:
            ValueError: If the starting point is not on a road.
        """
        self.rider_id = int(rider_id)
        if x is None or y is None:
            x, y = _spawn_point()
        self.x = int(x)
        self.y = int(y)
        if not PathPlanner.is_road((self.x, self.y)):
            raise ValueError("Riders must be placed on a road.")
        if speed is None:
            params = globalvar.get_value("params") or {}
            speed = params.get("default_rider_speed",
                                config.DEFAULT_PARAMS["default_rider_speed"])
        self.speed = int(speed)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.completed_orders = 0
        self.log = []
        self._planner = PathPlanner()
        self._record("spawn", None)
        logger.info("Rider %d spawned at (%d, %d) speed %d",
                    self.rider_id, self.x, self.y, self.speed)

    @property
    def position(self):
        """Current ``(x, y)`` position as a tuple."""
        return (self.x, self.y)

    @property
    def location(self):
        """Alias of :attr:`position`."""
        return self.position

    @property
    def pos(self):
        """Alias of :attr:`position`."""
        return self.position

    def get_position(self):
        """Return the current ``(x, y)`` position."""
        return self.position

    def get_location(self):
        """Return the current ``(x, y)`` position."""
        return self.position

    def _now(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick", 0)

    def _record(self, event, order_id):
        """Append an event to the rider's log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def move(self):
        """Advance the rider by one tick.

        Handles the state transitions:
            Idle -> Picking up when an assigned order is accepted,
            Picking up -> Delivering when the restaurant is reached,
            Delivering -> Idle when the customer is reached.

        Returns:
            List of Order objects completed during this tick.
        """
        completed = []
        if self.state == IDLE:
            if not self.orders:
                return completed
            self._accept(self.orders[0])

        if self.state == PICKING_UP:
            order = self.orders[0]
            self._advance(order.res_pos)
            if self.position == order.res_pos:
                self._arrive_at_merchant(order)
        elif self.state == DELIVERING:
            order = self.orders[0]
            self._advance(order.cus_pos)
            if self.position == order.cus_pos:
                completed.append(self._deliver(order))
        return completed

    def _accept(self, order):
        """Accept an assigned order and start heading to the restaurant."""
        order.status = "picking_up"
        order.accepted_tick = self._now()
        self.state = PICKING_UP
        self.path = self._planner.plan(self.position, order.res_pos)
        self._record("accepted_order", order.id)
        logger.debug("Rider %d accepted order %d", self.rider_id, order.id)

    def _arrive_at_merchant(self, order):
        """Handle arrival at the restaurant and plan the delivery leg."""
        self.state = DELIVERING
        order.status = "delivering"
        self.path = self._planner.plan(self.position, order.cus_pos)
        self._record("arrived_at_merchant", order.id)

    def _deliver(self, order):
        """Complete an order at the customer and release the rider."""
        order.complete(self._now())
        if self.orders and self.orders[0] is order:
            self.orders.pop(0)
        elif order in self.orders:
            self.orders.remove(order)
        self.state = IDLE
        self.path = []
        self.completed_orders += 1
        self._record("delivered_to_customer", order.id)
        logger.info("Rider %d delivered order %d", self.rider_id, order.id)
        return order

    def _advance(self, target):
        """Move up to ``speed`` units along the planned route toward ``target``.

        Movement is always along a street: each waypoint differs from the
        previous position in exactly one coordinate, so the rider turns only
        at right angles. If the planned path is exhausted before the target,
        the route is recomputed.
        """
        remaining = self.speed
        while remaining > 0:
            if not self.path:
                if self.position == target:
                    break
                self.path = self._planner.plan(self.position, target)
                if not self.path:
                    break
            next_x, next_y = self.path[0]
            dist = abs(next_x - self.x) + abs(next_y - self.y)
            if dist <= remaining:
                self.x, self.y = next_x, next_y
                remaining -= dist
                self.path.pop(0)
            else:
                if next_x != self.x:
                    self.x += remaining if next_x > self.x else -remaining
                else:
                    self.y += remaining if next_y > self.y else -remaining
                remaining = 0
        self.special_case = (self.position != target
                             and (self.x == target[0] or self.y == target[1]))

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "order_ids": [order.id for order in self.orders],
            "special_case": self.special_case,
            "completed_orders": self.completed_orders,
        }
