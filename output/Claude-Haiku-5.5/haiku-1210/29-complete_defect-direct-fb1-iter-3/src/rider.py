"""Rider model: state machine, movement, and event logging.

Rider states:
    0 = idle, 1 = picking up (en route to restaurant),
    2 = delivering (en route to customer).
"""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
DEFAULT_SPEED = 50
SPAWN_POINT = (50, 50)


def _current_tick():
    """Return the current simulated tick."""
    return globalvar.get_value("tick", 0)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement budget in units per tick.
        state: Integer state enum (0, 1 or 2).
        orders: Ordered list of assigned orders (served sequentially).
        special_case: True when moving in a straight line to the target.
        target: Current destination point, or None.
        path: Remaining waypoints to the current destination.
        log: List of event dictionaries for this rider.
    """

    def __init__(self, rider_id, x=SPAWN_POINT[0], y=SPAWN_POINT[1],
                 speed=DEFAULT_SPEED):
        """Create an idle rider and log its spawn event.

        Args:
            rider_id: Unique integer identifier.
            x: Initial x coordinate.
            y: Initial y coordinate.
            speed: Movement speed in units per tick.
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.target = None
        self.path = []
        self.log = []
        self._accepted_ids = set()
        self._record("spawn", None)

    @property
    def position(self):
        """Current position as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _record(self, event, order_id):
        """Append an event entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": _current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider #%d %s order=%s at (%d, %d)", self.rider_id,
                    event, order_id, self.x, self.y)

    def _set_target(self, target):
        """Set a new destination and plan the path to it.

        Args:
            target: Destination ``(x, y)``.
        """
        self.target = (int(target[0]), int(target[1]))
        occupied = {r.position for r in globalvar.get_value("riders", [])
                    if r is not self}
        self.path = PathPlanner.plan(self.position, self.target, occupied)
        self.special_case = (self.x == self.target[0]
                             or self.y == self.target[1])

    def on_order_accepted(self, order):
        """Accept an order that is present in ``self.orders``.

        Called by ``Order.assign_to`` and by ``move()`` for orders appended
        directly to ``self.orders``. Each order is accepted exactly once. An
        idle rider transitions to picking up (1) and heads to the restaurant;
        a busy rider simply queues the order.

        Args:
            order: The Order present in ``self.orders``.
        """
        if order.id in self._accepted_ids:
            return
        self._accepted_ids.add(order.id)
        if order.status == "pending":
            order.status = "assigned"
        if order.accepted_time is None:
            order.accepted_time = _current_tick()
        if order.rider_id is None:
            order.rider_id = self.rider_id
        self._record("accepted_order", order.id)
        if self.state == IDLE:
            self.state = PICKING_UP
            self._set_target(order.res_pos)

    def _resolve_arrivals(self):
        """Process arrivals at the current target and advance the state.

        Pickup arrival moves the rider to delivering (2) and targets the
        customer. Delivery arrival completes the order; the rider becomes
        idle (0) or proceeds to the next queued order.
        """
        while (not self.path and self.orders and self.target is not None
               and self.position == self.target):
            order = self.orders[0]
            if self.state == PICKING_UP:
                self.state = DELIVERING
                order.mark_delivering()
                self._record("arrived_at_merchant", order.id)
                self._set_target(order.cus_pos)
            elif self.state == DELIVERING:
                finished = self.orders.pop(0)
                finished.complete(_current_tick())
                self._record("delivered_to_customer", finished.id)
                if self.orders:
                    self.state = PICKING_UP
                    self._set_target(self.orders[0].res_pos)
                else:
                    self.state = IDLE
                    self.target = None
                    self.special_case = False
            else:
                break

    @staticmethod
    def _step(dx, dy, amount):
        """Return the (x, y) displacement for moving ``amount`` along an axis.

        Args:
            dx: Remaining x difference to the waypoint.
            dy: Remaining y difference to the waypoint.
            amount: Distance to move.

        Returns:
            Tuple ``(move_x, move_y)``.
        """
        if dx:
            return ((1 if dx > 0 else -1) * amount, 0)
        return (0, (1 if dy > 0 else -1) * amount)

    def move(self):
        """Advance the rider by one tick.

        First accepts any order in ``self.orders`` that has not yet been
        accepted (orders may be appended directly). Then spends up to
        ``speed`` units along the planned path, processing arrivals and
        state transitions as they occur.
        """
        for order in list(self.orders):
            if order.id not in self._accepted_ids:
                self.on_order_accepted(order)
        if not self.orders or self.state == IDLE:
            return
        if self.target is None:
            target = (self.orders[0].res_pos if self.state == PICKING_UP
                      else self.orders[0].cus_pos)
            self._set_target(target)
        budget = self.speed
        self._resolve_arrivals()
        while budget > 0 and self.path and self.state != IDLE:
            next_x, next_y = self.path[0]
            dx = next_x - self.x
            dy = next_y - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = next_x, next_y
                self.path.pop(0)
                budget -= dist
            else:
                move_x, move_y = self._step(dx, dy, budget)
                self.x += move_x
                self.y += move_y
                budget = 0
            self._resolve_arrivals()

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "order_ids": [order.id for order in self.orders],
            "special_case": self.special_case,
        }
