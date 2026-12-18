"""Rider model: position, state machine, route following and event logging.

State machine:
    Idle (0) -> Picking Up (1) when an assigned order is accepted,
    Picking Up (1) -> Delivering (2) on arrival at the restaurant,
    Delivering (2) -> Idle (0) on delivery to the customer.
"""

import logging
from collections import deque

import config
import globalvar
import order_model
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Deterministic initial attributes for every newly spawned rider.
# (50, 100) lies on a horizontal street mid-block: on a road, and not at an
# integer-hundreds point (which denotes restaurant/customer locations).
SPAWN_POSITION = (50, 100)
DEFAULT_SPEED = 10        # units per tick

_planner = PathPlanner()


def _manhattan(a, b):
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class Rider:
    """A delivery rider who moves along streets and serves orders.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current X coordinate.
        y (int): Current Y coordinate.
        speed (int): Movement speed in units per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list): Orders currently assigned to this rider.
        special_case (bool): True while the rider is waiting for a blocked cell.
        current_order (Order | None): Order being served right now.
        route (deque): Remaining unit-step points of the current route.
        log (list): Event entries; each has keys event, order_id, time, and more.
    """

    def __init__(self, rider_id):
        """Create a rider at the spawn position with the default speed.

        Args:
            rider_id (int): Unique identifier allocated by the system.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = SPAWN_POSITION
        self.speed = DEFAULT_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.current_order = None
        self.route = deque()
        self.wait_ticks = 0
        self.log = []
        self._record("spawn", None)
        logger.info("Rider %d spawned at (%d, %d) speed %d",
                    self.rider_id, self.x, self.y, self.speed)

    @property
    def position(self):
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    def _record(self, event, order_id):
        """Append an event entry to the rider's log.

        Args:
            event (str): One of spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer.
            order_id (int | None): Related order ID, if any.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": globalvar.get_value("time", 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _pending_orders(self):
        """Return orders appended to this rider that have not been accepted yet."""
        return [o for o in self.orders
                if o.status in (order_model.ORDER_CREATED,
                                order_model.ORDER_ASSIGNED)]

    def _is_occupied(self, point):
        """Return True if another moving rider currently stands on ``point``.

        Idle riders are parked and do not block traffic.
        """
        for other in globalvar.get_value("riders", []) or []:
            if other is not self and other.state != STATE_IDLE \
                    and other.position == point:
                return True
        return False

    def _set_route(self, target):
        """Plan a route from the current position to ``target``."""
        route = _planner.plan_route(self.position, target)
        if route is None:
            logger.warning("Rider %d has no route to %s", self.rider_id, target)
            route = []
        self.route = deque(route)

    def _accept_next_order(self):
        """Accept the nearest pending order when idle.

        Returns:
            bool: True if an order was accepted.
        """
        if self.state != STATE_IDLE:
            return False
        pending = self._pending_orders()
        if not pending:
            return False
        order = min(pending,
                    key=lambda o: (_manhattan(self.position, o.res_pos), o.id))
        if order.status == order_model.ORDER_CREATED:
            order.assign_to(self.rider_id)
        order.mark_picking_up()
        self.current_order = order
        self.state = STATE_PICKING_UP
        self._record("accepted_order", order.id)
        self._set_route(order.res_pos)
        return True

    def _advance_stage(self, completed):
        """Handle the end of the current route (arrival at a destination).

        Args:
            completed (list): Collects orders delivered during this call.

        Returns:
            bool: True if progress was made and the movement loop should continue.
        """
        order = self.current_order
        if order is None:
            logger.error("Rider %d inconsistent: busy without an order", self.rider_id)
            self.state = STATE_IDLE
            return self._accept_next_order()

        if self.state == STATE_PICKING_UP:
            order.mark_picked_up()
            self.state = STATE_DELIVERING
            self._record("arrived_at_merchant", order.id)
            self._set_route(order.cus_pos)
            return True

        if self.state == STATE_DELIVERING:
            order.mark_completed()
            if order in self.orders:
                self.orders.remove(order)
            self.current_order = None
            self.state = STATE_IDLE
            self._record("delivered_to_customer", order.id)
            completed.append(order)
            logger.info("Rider %d delivered order %d", self.rider_id, order.id)
            return self._accept_next_order()
        return False

    def move(self):
        """Advance the rider by one tick.

        The rider accepts a pending order if idle, then moves up to ``speed``
        units along its route. Stops early when the next cell is occupied by
        another moving rider, waiting up to ``DEADLOCK_WAIT_LIMIT`` ticks before
        proceeding to avoid deadlock.

        Returns:
            list: Orders completed (delivered) during this tick.
        """
        completed = []
        if self.state == STATE_IDLE:
            self._accept_next_order()

        budget = self.speed
        while budget > 0:
            if not self.route:
                if self.state == STATE_IDLE or not self._advance_stage(completed):
                    break
                continue

            step = self.route[0]
            if self._is_occupied(step):
                if self.wait_ticks < config.DEADLOCK_WAIT_LIMIT:
                    self.wait_ticks += 1
                    self.special_case = True
                    break
                logger.debug("Rider %d breaks a possible deadlock at %s",
                             self.rider_id, step)

            self.wait_ticks = 0
            self.special_case = False
            self.x, self.y = self.route.popleft()
            budget -= 1
        return completed

    def reset_after_error(self):
        """Restore a consistent state after an unexpected error.

        Clears the route, returns the rider to idle, and reverts the current
        order to assigned so that it will be served again.
        """
        self.route = deque()
        self.wait_ticks = 0
        self.special_case = False
        if self.current_order is not None and \
                self.current_order.status != order_model.ORDER_COMPLETED:
            self.current_order.status = order_model.ORDER_ASSIGNED
        self.current_order = None
        self.state = STATE_IDLE
        logger.warning("Rider %d state reset after error", self.rider_id)

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "log": self.log,
        }

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={self.state}, orders={len(self.orders)})")
