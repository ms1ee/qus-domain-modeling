"""Rider entity: state machine, street movement, and event log."""

import logging

from globalvar import get_value
from order_model import CELL_SIZE, Order, current_tick
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Distance covered per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: All orders ever assigned to this rider (history included).
            An order is assigned by appending it to this list.
        special_case: True when the rider shares a street line with its
            current target and moves in a straight line.
        path: Remaining waypoints of the current route.
        log: List of event dictionaries with keys including "event" and
            "order_id".
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2
    STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}

    DEFAULT_SPEED = 10
    DEFAULT_X = 400
    DEFAULT_Y = 400

    EVENT_SPAWN = "spawn"
    EVENT_ACCEPTED = "accepted_order"
    EVENT_ARRIVED = "arrived_at_merchant"
    EVENT_DELIVERED = "delivered_to_customer"

    def __init__(self, rider_id, x=DEFAULT_X, y=DEFAULT_Y, speed=DEFAULT_SPEED):
        """Create a rider on the road network.

        Args:
            rider_id: Unique integer identifier.
            x: Initial x coordinate (default 400).
            y: Initial y coordinate (default 400).
            speed: Units travelled per tick (default 10).
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = Rider.IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.log = []
        self._planner = PathPlanner()
        self._record(Rider.EVENT_SPAWN, None)

    @property
    def position(self):
        """Current (x, y) position as a tuple."""
        return (self.x, self.y)

    @property
    def location(self):
        """Alias of ``position``."""
        return (self.x, self.y)

    def active_orders(self):
        """Return orders that have not been completed yet."""
        return [order for order in self.orders if order.status != Order.COMPLETED]

    def is_idle(self):
        """Return True when the rider is idle and has no active orders."""
        return self.state == Rider.IDLE and not self.active_orders()

    def current_order(self):
        """Return the order the rider is currently serving, if any."""
        if self.state == Rider.IDLE:
            return None
        active = self.active_orders()
        return active[0] if active else None

    def move(self):
        """Advance the rider by one tick.

        Handles state transitions (idle -> picking up -> delivering -> idle)
        and their log entries. Leftover movement budget is used on the next
        leg of the route when an arrival happens mid-tick.
        """
        if self.state == Rider.IDLE and not self._accept_next_order():
            return
        budget = self.speed
        while True:
            budget = self._follow_path(budget)
            if self.path:
                break
            if not self._on_arrival():
                break

    def _accept_next_order(self):
        """Start the first order appended to this rider and not yet started.

        Returns:
            True if an order was accepted, otherwise False.
        """
        waiting = [
            order for order in self.orders
            if order.status in (Order.PENDING, Order.ASSIGNED)
        ]
        if not waiting:
            return False
        order = waiting[0]
        self.state = Rider.PICKING_UP
        order.rider_id = self.rider_id
        order.status = Order.PICKING_UP
        order.accepted_tick = current_tick()
        self._set_route(order.res_pos)
        self._record(Rider.EVENT_ACCEPTED, order)
        return True

    def _on_arrival(self):
        """Handle reaching the end of the current route.

        Returns:
            True when a new route was set and movement should continue,
            False when the rider has nothing more to do this tick.
        """
        order = self.current_order()
        if order is None:
            return False
        if self.state == Rider.PICKING_UP:
            self.state = Rider.DELIVERING
            order.status = Order.DELIVERING
            order.picked_up_tick = current_tick()
            self._record(Rider.EVENT_ARRIVED, order)
            self._set_route(order.cus_pos)
            return True
        if self.state == Rider.DELIVERING:
            self._complete(order)
            return self._accept_next_order()
        return False

    def _complete(self, order):
        """Finish an order, release the rider, and record efficiency."""
        order.mark_completed(current_tick())
        self._record(Rider.EVENT_DELIVERED, order)
        self.state = Rider.IDLE
        self.path = []
        self.special_case = False
        logger.debug("Rider %s completed order %s", self.rider_id, order.id)

    def _set_route(self, target):
        """Plan a street route from the current position to ``target``."""
        self.path = self._planner.plan(self.position, target, avoid=self._occupied_nodes())
        self.special_case = self.x == target[0] or self.y == target[1]

    def _occupied_nodes(self):
        """Return intersections occupied by other riders (conflict avoidance)."""
        nodes = set()
        for other in get_value("riders") or []:
            if other is self:
                continue
            if other.x % CELL_SIZE == 0 and other.y % CELL_SIZE == 0:
                nodes.add(other.position)
        return nodes

    def _follow_path(self, budget):
        """Move along the waypoint list using up to ``budget`` units.

        Args:
            budget: Remaining movement units for this tick.

        Returns:
            Unused movement units.
        """
        while budget > 0 and self.path:
            tx, ty = self.path[0]
            dx = tx - self.x
            dy = ty - self.y
            distance = abs(dx) + abs(dy)
            if distance <= budget:
                self.x, self.y = tx, ty
                budget -= distance
                self.path.pop(0)
                continue
            move_x = min(abs(dx), budget)
            self.x += move_x if dx >= 0 else -move_x
            budget -= move_x
            move_y = min(abs(dy), budget)
            self.y += move_y if dy >= 0 else -move_y
            budget -= move_y
        return budget

    def _record(self, event, order):
        """Append a status-change entry to the rider's log."""
        entry = {
            "tick": current_tick(),
            "event": event,
            "order_id": order.id if order is not None else None,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": Rider.STATE_NAMES[self.state],
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s", self.rider_id, entry)

    def __repr__(self):
        return f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), state={self.state})"
