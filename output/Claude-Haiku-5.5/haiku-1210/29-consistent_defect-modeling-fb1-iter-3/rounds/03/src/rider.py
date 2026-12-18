"""Rider entity: state transitions, movement and delivery logging."""

import logging

from globalvar import get_value
from order_model import (
    STATUS_ASSIGNED,
    STATUS_COMPLETED,
    STATUS_CREATED,
    STATUS_DELIVERING,
    STATUS_PICKING_UP,
)
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

DEFAULT_SPEED = 20
SPAWN_X = 400
SPAWN_Y = 400

_QUEUED_STATUSES = (STATUS_CREATED, STATUS_ASSIGNED)
_planner = PathPlanner()


def _clamp_step(delta, budget):
    """Return a signed step toward ``delta`` no larger than ``budget``."""
    if delta == 0 or budget <= 0:
        return 0
    magnitude = min(abs(delta), budget)
    return magnitude if delta > 0 else -magnitude


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id (int): Unique identifier.
        x, y (int): Current coordinates.
        speed (int): Distance units travelled per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): All orders assigned to this rider, including
            completed ones kept as delivery history.
        special_case (bool): True while on a straight-line special route.
        path (list[tuple[int, int]]): Remaining waypoints.
        current_order (Order | None): Order being served right now.
        log (list[dict]): Status change history with keys including
            "event" and "order_id".
    """

    def __init__(self, rider_id, x=SPAWN_X, y=SPAWN_Y, speed=DEFAULT_SPEED):
        """Create a rider and log its spawn event.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (default 400).
            y: Initial y coordinate (default 400).
            speed: Units per tick (default 20).
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.current_order = None
        self.log = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Bookkeeping helpers
    # ------------------------------------------------------------------
    def _record(self, event, order_id):
        """Append a status change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": get_value("current_tick", 0),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider #%d: %s (order %s)", self.rider_id, event, order_id)

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def active_order_count(self):
        """Return the number of orders not yet completed."""
        return len(self.active_orders())

    def has_assigned_orders(self):
        """Return True when an order is waiting to be started."""
        return any(o.status in _QUEUED_STATUSES for o in self.orders)

    def is_idle(self):
        """Return True when the rider is free for a new order."""
        return self.state == IDLE and not self.has_assigned_orders()

    def _next_assigned_order(self):
        """Return the earliest queued-but-not-started order, if any."""
        for order in self.orders:
            if order.status in _QUEUED_STATUSES:
                return order
        return None

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _accept(self, order):
        """Idle -> picking up: begin the trip to the restaurant."""
        order.status = STATUS_PICKING_UP
        order.rider_id = self.rider_id
        self.current_order = order
        self.state = PICKING_UP
        goal = order.restaurant
        self.special_case = _planner.is_special_case((self.x, self.y), goal)
        self.path = _planner.plan_route((self.x, self.y), goal)
        self._record("accepted_order", order.id)

    def _on_path_complete(self):
        """Handle arrival at the end of the current route."""
        order = self.current_order
        if order is None:
            self.state = IDLE
            return
        if self.state == PICKING_UP:
            # Picking up -> delivering on arrival at the restaurant.
            self._record("arrived_at_merchant", order.id)
            self.state = DELIVERING
            order.status = STATUS_DELIVERING
            goal = order.customer
            self.special_case = _planner.is_special_case((self.x, self.y), goal)
            self.path = _planner.plan_route((self.x, self.y), goal)
            if not self.path:
                self._on_path_complete()
        elif self.state == DELIVERING:
            self._deliver()

    def _deliver(self):
        """Delivering -> idle: complete the order and release the rider."""
        order = self.current_order
        order.complete(get_value("current_tick", 0))
        self._record("delivered_to_customer", order.id)
        self.current_order = None
        self.state = IDLE
        self.special_case = False
        self.path = []
        logger.info("Order #%d delivered by rider #%d",
                    order.id, self.rider_id)
        # Start the next queued order immediately if one is waiting.
        nxt = self._next_assigned_order()
        if nxt is not None:
            self._accept(nxt)

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _advance(self, budget):
        """Travel along the planned path using at most ``budget`` units."""
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            remaining = abs(dx) + abs(dy)
            if remaining <= budget:
                self.x, self.y = tx, ty
                budget -= remaining
                self.path.pop(0)
            else:
                step_x = _clamp_step(dx, budget)
                self.x += step_x
                budget -= abs(step_x)
                step_y = _clamp_step(dy, budget)
                self.y += step_y
                budget -= abs(step_y)

    def move(self):
        """Advance the rider by one tick.

        Performs the idle -> picking up transition when an order is waiting,
        moves along the current route, and triggers arrival handling when the
        route is finished.
        """
        if self.state == IDLE:
            order = self._next_assigned_order()
            if order is None:
                return
            self._accept(order)
        if self.path:
            self._advance(self.speed)
        if not self.path and self.current_order is not None:
            self._on_path_complete()

    def recover(self):
        """Reset an inconsistent rider to a safe idle state.

        Orders that were mid-delivery are returned to the assigned queue so
        they are retried later.
        """
        for order in self.orders:
            if order.status in (STATUS_PICKING_UP, STATUS_DELIVERING):
                order.status = STATUS_ASSIGNED
        self.current_order = None
        self.state = IDLE
        self.path = []
        self.special_case = False
        logger.warning("Rider #%d recovered to idle state", self.rider_id)

    # ------------------------------------------------------------------
    # Persistence
    # ------------------------------------------------------------------
    def to_dict(self):
        """Serialise the rider to a JSON-compatible dict."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
            "log": self.log,
        }

    @classmethod
    def from_dict(cls, data, orders_by_id):
        """Rebuild a rider from ``to_dict`` output.

        Args:
            data: Serialised rider data.
            orders_by_id: Mapping of order ID to Order objects.

        Returns:
            Rider: Restored rider with its route recomputed.
        """
        rider = cls(data["rider_id"], data["x"], data["y"], data["speed"])
        rider.state = int(data["state"])
        rider.special_case = bool(data.get("special_case", False))
        rider.orders = [orders_by_id[i] for i in data.get("order_ids", [])
                        if i in orders_by_id]
        rider.log = list(data.get("log", []))
        for order in rider.orders:
            if order.status in (STATUS_PICKING_UP, STATUS_DELIVERING):
                rider.current_order = order
                break
        if rider.current_order is not None:
            goal = (rider.current_order.restaurant
                    if rider.state == PICKING_UP
                    else rider.current_order.customer)
            rider.path = _planner.plan_route((rider.x, rider.y), goal)
        return rider
