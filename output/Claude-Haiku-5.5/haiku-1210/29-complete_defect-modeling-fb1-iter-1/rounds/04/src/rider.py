"""Rider model: lifecycle state machine, movement and event logging.

Rider states:
    0 = idle, 1 = picking up (en route to restaurant), 2 = delivering.

Transitions:
    idle -> picking up  when an assigned order is accepted
    picking up -> delivering  on arrival at the restaurant
    delivering -> idle  on delivery to the customer (or picks up next order)

Event log entries are dicts with keys ``tick``, ``event``, ``order_id``, ``x``,
``y`` and ``rider_id``. Events: ``spawn``, ``accepted_order``,
``arrived_at_merchant``, ``delivered_to_customer``.
"""

import logging

import globalvar
from grid import LATTICE_STEP
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

DEFAULT_SPEED = 50
SPAWN_POINT = (0, 0)

# Order statuses that mean "not yet picked up by any rider".
_UNSTARTED_STATUSES = ("pending", "assigned")

_PLANNER = PathPlanner()


def _current_tick():
    """Return the simulated time from the global store (0 if unset)."""
    try:
        return int(globalvar.get_value("current_tick"))
    except KeyError:
        return 0


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current integer coordinates.
        speed: Movement speed in units per tick.
        state: Lifecycle state (0, 1 or 2).
        orders: Orders assigned to this rider and not yet delivered.
        special_case: True while the current leg is a straight run
            directly above/below or left/right of the target.
        log: Chronological list of status-change events.
        current_order: Order being served right now, or None.
        route: Remaining lattice points of the current leg.
    """

    def __init__(self, rider_id, speed=DEFAULT_SPEED):
        if speed <= 0:
            raise ValueError("rider speed must be positive")
        self.rider_id = rider_id
        self.x, self.y = SPAWN_POINT
        self.speed = speed
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.current_order = None
        self.route = []
        self._progress = 0
        self._record("spawn", None)

    @property
    def position(self):
        """Current position as a tuple (x, y)."""
        return (self.x, self.y)

    def move(self, occupied=None):
        """Advance the rider by one tick.

        Args:
            occupied: Optional dict mapping lattice points to the lowest
                rider ID currently standing there. A rider waits when its
                next point is held by a rider with a lower ID, which avoids
                path conflicts without creating deadlocks.
        """
        tick = _current_tick()
        if self.current_order is None and not self._accept_next_order():
            return
        if self.route:
            if self._is_blocked(occupied):
                return
            self._advance()
        while not self.route and self.current_order is not None:
            self._handle_arrival(tick)

    def recover(self):
        """Restore a consistent state after an unexpected error."""
        logger.warning("Recovering rider %s", self.rider_id)
        self._progress = 0
        order = self.current_order
        if order is None:
            self.route = []
            self.state = STATE_IDLE
            self.special_case = False
            return
        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            order.status = "picking_up"
        goal = order.res_center if self.state == STATE_PICKING_UP else order.cus_center
        try:
            self._route_to(goal)
        except RuntimeError:
            self.route = []

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        entry = {
            "tick": _current_tick(),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "rider_id": self.rider_id,
        }
        self.log.append(entry)
        logger.info("rider %s %s order=%s at (%s,%s)",
                    self.rider_id, event, order_id, self.x, self.y)

    def _accept_next_order(self):
        """Accept the next unstarted order in ``orders``.

        Orders are assigned by appending them to ``orders``; the order's
        status may still be ``pending`` at that point, so both ``pending``
        and ``assigned`` orders are accepted.

        Returns:
            True if an order was accepted, otherwise False.
        """
        for order in self.orders:
            if order.status in _UNSTARTED_STATUSES:
                if order.rider_id is None:
                    order.rider_id = self.rider_id
                self.current_order = order
                order.status = "picking_up"
                self.state = STATE_PICKING_UP
                self._record("accepted_order", order.id)
                self._plan_leg(order.res_center)
                return True
        return False

    def _route_to(self, goal):
        """Plan a route from the current position to ``goal``."""
        start = (self.x, self.y)
        route = _PLANNER.plan(start, goal, self.speed)
        self.route = [(wp.x, wp.y) for wp in route.waypoints]
        self.special_case = _PLANNER.is_special_case(start, goal)
        return route

    def _plan_leg(self, goal):
        """Plan a leg and add its distance to the current order."""
        route = self._route_to(goal)
        if self.current_order is not None:
            self.current_order.distance += route.total_distance
        return route

    def _is_blocked(self, occupied):
        """Return True if a lower-ID rider holds the next lattice point."""
        if not occupied or not self.route:
            return False
        owner = occupied.get(self.route[0])
        return owner is not None and owner < self.rider_id

    def _advance(self):
        """Consume this tick's movement budget along the route."""
        self._progress += self.speed
        while self.route and self._progress >= LATTICE_STEP:
            self.x, self.y = self.route.pop(0)
            self._progress -= LATTICE_STEP
        if not self.route:
            self._progress = 0

    def _handle_arrival(self, tick):
        """Process arrival at the current leg's destination."""
        order = self.current_order
        if order is None:
            return
        if self.state == STATE_PICKING_UP:
            self._record("arrived_at_merchant", order.id)
            order.status = "delivering"
            self.state = STATE_DELIVERING
            self._plan_leg(order.cus_center)
            return
        order.complete(tick)
        self._record("delivered_to_customer", order.id)
        if order in self.orders:
            self.orders.remove(order)
        self.current_order = None
        self.state = STATE_IDLE
        self._progress = 0
