"""Rider model: state transitions, movement and delivery log.

Rider states:
    0 (IDLE): available for new orders.
    1 (PICKING_UP): en route to the restaurant.
    2 (DELIVERING): en route to the customer.

Events written to ``Rider.log``: "spawn", "accepted_order",
"arrived_at_merchant", "delivered_to_customer".

On delivery the order is completed (status "completed", timing recorded) and
removed from the rider's active list. The order itself remains in the global
order list as delivery history. The rider then becomes idle and releases its
resource; a queued order is accepted on the next tick.
"""

import logging

import globalvar
from order_model import (
    STATUS_ASSIGNED,
    STATUS_COMPLETED,
    STATUS_DELIVERING,
    STATUS_PICKING_UP,
)
from path_planner import PathPlanner
from settings import (
    MAX_LOG_ENTRIES,
    MAX_WAIT_TICKS,
    RIDER_SPEED,
    RIDER_START_X,
    RIDER_START_Y,
)

logger = logging.getLogger(__name__)

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


class Rider:
    """A delivery rider that follows street routes and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Distance covered per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Active orders assigned to this rider (completed ones are removed).
        special_case: True when the current route is a single straight segment.
        current_order: Order being served right now, or None.
        path: Remaining waypoints of the current route.
        log: List of event dicts with keys event, order_id, time, x, y.
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2

    STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create an idle rider at the start point (default 400, 450).

        The start point lies on a street (x = 400) but is not an intersection,
        so it is a road point rather than a restaurant/customer point.

        Args:
            rider_id: Unique integer identifier.
            x: Optional starting x coordinate.
            y: Optional starting y coordinate.
            speed: Optional speed in units per tick (default 10).
        """
        self.rider_id = int(rider_id)
        self.x = RIDER_START_X if x is None else int(x)
        self.y = RIDER_START_Y if y is None else int(y)
        self.speed = RIDER_SPEED if speed is None else int(speed)
        self.state = Rider.IDLE
        self.orders = []
        self.special_case = False
        self.current_order = None
        self.path = []
        self.wait_ticks = 0
        self.log = []
        self._planner = PathPlanner()
        self._record(EVENT_SPAWN, None)
        logger.info("Rider %d created at (%d, %d)", self.rider_id, self.x, self.y)

    # ------------------------------------------------------------------ #
    # Accessors
    # ------------------------------------------------------------------ #
    @property
    def position(self):
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def location(self):
        """Alias of :attr:`position`."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Human-readable state name."""
        return Rider.STATE_NAMES.get(self.state, "unknown")

    def active_orders(self):
        """Return orders that are assigned and not yet completed."""
        return [o for o in self.orders if o.status != STATUS_COMPLETED]

    def active_order_count(self):
        """Return the number of orders not yet completed."""
        return len(self.active_orders())

    def is_idle(self):
        """Return True if the rider is idle and has no active orders."""
        return self.state == Rider.IDLE and self.active_order_count() == 0

    # ------------------------------------------------------------------ #
    # Simulation
    # ------------------------------------------------------------------ #
    def move(self):
        """Advance the rider by one tick.

        Handles the state transitions:
            Idle -> Picking up when an order is assigned (accepted_order).
            Picking up -> Delivering on reaching the restaurant
                (arrived_at_merchant).
            Delivering -> Idle on delivery (delivered_to_customer); the next
                queued order, if any, is accepted on the following tick.
        """
        if self.current_order is None and not self._accept_next_order():
            return
        if self.path and not self._is_blocked():
            self._advance(self.speed)
        self._handle_arrivals()

    def restore_route(self):
        """Rebuild the current order and route from the order statuses.

        Used after loading saved state or recovering from an error.
        """
        self.current_order = None
        self.path = []
        for order in self.orders:
            if order.status == STATUS_PICKING_UP:
                self.current_order = order
                self.state = Rider.PICKING_UP
                self._set_route(order.res_pos)
                return
            if order.status == STATUS_DELIVERING:
                self.current_order = order
                self.state = Rider.DELIVERING
                self._set_route(order.cus_pos)
                return
        self.state = Rider.IDLE

    def _accept_next_order(self):
        """Start serving the nearest assigned order (multi-destination optimisation).

        Returns:
            bool: True if an order was accepted, False if none is pending.
        """
        pending = [o for o in self.orders if o.status == STATUS_ASSIGNED]
        if not pending:
            self.current_order = None
            self.state = Rider.IDLE
            self.path = []
            return False
        order = min(pending, key=lambda o: abs(o.res_pos[0] - self.x) + abs(o.res_pos[1] - self.y))
        order.status = STATUS_PICKING_UP
        self.current_order = order
        self.state = Rider.PICKING_UP
        self._set_route(order.res_pos)
        self._record(EVENT_ACCEPTED, order.id)
        return True

    def _handle_arrivals(self):
        """Process arrivals at the current route target until the route is non-empty."""
        while self.current_order is not None and not self.path:
            order = self.current_order
            if self.state == Rider.PICKING_UP:
                self.state = Rider.DELIVERING
                order.status = STATUS_DELIVERING
                self._set_route(order.cus_pos)
                self._record(EVENT_ARRIVED_MERCHANT, order.id)
            elif self.state == Rider.DELIVERING:
                order.complete(globalvar.get_value("time", 0))
                self._record(EVENT_DELIVERED, order.id)
                if order in self.orders:
                    self.orders.remove(order)
                self.current_order = None
                self.state = Rider.IDLE
                self.path = []
                self.special_case = False
                return
            else:
                return

    def _set_route(self, target):
        """Plan a route from the current position to ``target``."""
        self.path = self._planner.plan_route(self.position, target)
        self.special_case = len(self.path) == 1

    def _is_blocked(self):
        """Return True if a moving peer occupies the next waypoint.

        After ``MAX_WAIT_TICKS`` consecutive waits the rider proceeds anyway,
        which prevents deadlock between riders waiting on each other.
        """
        next_point = self.path[0]
        for other in globalvar.get_value("riders", []):
            if other is self or other.state == Rider.IDLE:
                continue
            if other.position == next_point:
                if self.wait_ticks < MAX_WAIT_TICKS:
                    self.wait_ticks += 1
                    return True
                logger.warning("Rider %d proceeds despite congestion (deadlock avoidance).",
                               self.rider_id)
                self.wait_ticks = 0
                return False
        self.wait_ticks = 0
        return False

    def _advance(self, budget):
        """Move along the waypoints using up to ``budget`` units of distance."""
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            elif dy != 0:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            else:
                self.path.pop(0)
                continue
            budget -= step
            if (self.x, self.y) == (tx, ty):
                self.path.pop(0)

    def _record(self, event, order_id):
        """Append an event to the rider log (bounded by MAX_LOG_ENTRIES)."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": globalvar.get_value("time", 0),
            "x": self.x,
            "y": self.y,
        }
        self.log.append(entry)
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]
        logger.info("Rider %d event=%s order=%s at (%d, %d)",
                    self.rider_id, event, order_id, self.x, self.y)

    # ------------------------------------------------------------------ #
    # Serialisation
    # ------------------------------------------------------------------ #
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
            "log": list(self.log),
        }

    @classmethod
    def from_dict(cls, data, orders_by_id):
        """Rebuild a rider from :meth:`to_dict` output.

        Args:
            data: Serialised rider dict.
            orders_by_id: Mapping of order ID to Order objects.

        Returns:
            Rider: The restored rider.
        """
        rider = cls(data["rider_id"], data["x"], data["y"], data["speed"])
        rider.orders = [orders_by_id[i] for i in data.get("order_ids", []) if i in orders_by_id]
        rider.special_case = bool(data.get("special_case", False))
        rider.log = list(data.get("log", []))
        rider.restore_route()
        return rider

    def __repr__(self):
        return "Rider(id=%d, pos=(%d, %d), state=%s)" % (
            self.rider_id, self.x, self.y, self.state_name)
