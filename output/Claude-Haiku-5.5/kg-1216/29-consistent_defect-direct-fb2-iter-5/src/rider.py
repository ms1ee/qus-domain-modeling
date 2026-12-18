"""Rider model: state machine, street-based movement and event logging.

Rider states:
    0 (STATE_IDLE): no active orders.
    1 (STATE_PICKING_UP): en route to the restaurant.
    2 (STATE_DELIVERING): en route to the customer.

Appending an order to ``rider.orders`` assigns it to the rider and starts the
Idle -> Picking Up transition if the rider is idle. :meth:`Rider.move`
advances the rider by one tick and performs arrival transitions. Each
transition writes an entry to ``rider.log``.
"""

import logging

import globalvar
from order_model import (STATUS_ASSIGNED, STATUS_COMPLETED, STATUS_CREATED,
                         STATUS_DELIVERING)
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

DEFAULT_SPEED = 10
MOVEMENT_SPEED = 20
SPAWN_POSITION = (400, 400)

_PLANNER = PathPlanner()


def _current_tick():
    """Return the current simulated tick from the global store."""
    return globalvar.get_value("tick", 0)


def _advance_towards(rider, target, budget):
    """Move ``rider`` toward ``target`` along an axis-aligned segment.

    Args:
        rider: The rider to move.
        target: ``(x, y)`` waypoint.
        budget: Remaining movement units for this tick.

    Returns:
        Tuple ``(remaining_budget, reached)``.
    """
    tx, ty = target
    dx = tx - rider.x
    dy = ty - rider.y
    distance = abs(dx) + abs(dy)
    if distance <= budget:
        rider.x, rider.y = tx, ty
        return budget - distance, True

    move_left = budget
    if dx != 0 and move_left > 0:
        step = min(move_left, abs(dx))
        rider.x += step if dx > 0 else -step
        move_left -= step
    if dy != 0 and move_left > 0:
        step = min(move_left, abs(dy))
        rider.y += step if dy > 0 else -step
        move_left -= step
    return 0, False


class _OrderList(list):
    """List of a rider's orders that assigns and accepts orders on append."""

    def __init__(self, owner):
        """Create an empty order list bound to ``owner`` (a Rider)."""
        super().__init__()
        self._owner = owner

    def append(self, order):
        """Append ``order``, assign it to the owner and accept it if idle."""
        super().append(order)
        self._owner._on_order_appended(order)


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position.
        speed: Speed attribute in units per tick (initially 10).
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: All orders ever assigned, including completed ones.
        special_case: True when the current leg is a straight line to the
            target (directly above, below or beside it).
        route: Remaining waypoints of the current leg.
        log: List of event dicts with keys "event" and "order_id".
    """

    def __init__(self, rider_id, x=SPAWN_POSITION[0], y=SPAWN_POSITION[1],
                 speed=DEFAULT_SPEED):
        """Create a rider and record its spawn event.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (must lie on a street).
            y: Initial y coordinate (must lie on a street).
            speed: Speed attribute in units per tick (initially 10).
        """
        self.rider_id = rider_id
        self.x = int(x)
        self.y = int(y)
        self.speed = speed
        self.state = STATE_IDLE
        self.orders = _OrderList(self)
        self.special_case = False
        self.route = []
        self.log = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Queries
    # ------------------------------------------------------------------
    @property
    def position(self):
        """Current position as a ``[x, y]`` list."""
        return [self.x, self.y]

    @property
    def location(self):
        """Current position as a ``[x, y]`` list (alias of :attr:`position`)."""
        return [self.x, self.y]

    @property
    def state_name(self):
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self):
        """Return the first order that is not completed, or None.

        An order with status "created" is marked as assigned to this rider.
        """
        for order in self.orders:
            if order.status == STATUS_COMPLETED:
                continue
            if order.status == STATUS_CREATED:
                order.assign_to(self.rider_id)
            return order
        return None

    def active_order_count(self):
        """Return the number of orders not yet completed."""
        return sum(1 for order in self.orders if order.status != STATUS_COMPLETED)

    def is_idle(self):
        """Return True if the rider has no active orders."""
        return self.active_order_count() == 0

    # ------------------------------------------------------------------
    # State transitions and movement
    # ------------------------------------------------------------------
    def _on_order_appended(self, order):
        """Assign an appended order and accept it if the rider is idle."""
        if order.status == STATUS_CREATED:
            order.assign_to(self.rider_id)
        if self.state == STATE_IDLE:
            self.accept_new_orders()

    def accept_new_orders(self):
        """Start serving an assigned order if the rider is idle.

        Performs the Idle -> Picking Up transition and logs "accepted_order".

        Returns:
            True if a new order was accepted, otherwise False.
        """
        if self.state != STATE_IDLE:
            return False
        order = self.current_order()
        if order is None:
            return False
        self.state = STATE_PICKING_UP
        self._record("accepted_order", order.id)
        self._plan_route_to(order.res_pos)
        self._settle()
        return True

    def move(self):
        """Advance the rider by one tick.

        Moves up to ``MOVEMENT_SPEED`` units along the planned route and
        performs any state transitions triggered by arrival at a waypoint.
        """
        if self.current_order() is None:
            if self.state != STATE_IDLE:
                self.state = STATE_IDLE
                self.route = []
                self.special_case = False
            return

        if self.state == STATE_IDLE:
            self.accept_new_orders()

        budget = MOVEMENT_SPEED
        while budget > 0 and self.route:
            budget, reached = _advance_towards(self, self.route[0], budget)
            if not reached:
                break
            self.route.pop(0)

        if not self.route:
            self._settle()

    def recover(self):
        """Rebuild the route and state from the order list after an error."""
        self.route = []
        order = self.current_order()
        if order is None:
            self.state = STATE_IDLE
            self.special_case = False
            return
        if order.status == STATUS_DELIVERING:
            self.state = STATE_DELIVERING
            self._plan_route_to(order.cus_pos)
        else:
            self.state = STATE_PICKING_UP
            self._plan_route_to(order.res_pos)
        logger.warning("Rider %d recovered to state %s", self.rider_id,
                       self.state_name)

    def check_consistency(self):
        """Verify that the rider state matches its current order.

        Repairs the rider with :meth:`recover` when a mismatch is found.

        Returns:
            True if the rider was consistent, False if it was repaired.
        """
        order = self.current_order()
        if order is None:
            expected = STATE_IDLE
        elif order.status == STATUS_ASSIGNED:
            expected = STATE_PICKING_UP
        else:
            expected = STATE_DELIVERING
        if expected != self.state:
            self.recover()
            return False
        return True

    def _settle(self):
        """Handle arrivals while the current route is empty.

        Arrival at the restaurant switches to Delivering and plans the route
        to the customer. Arrival at the customer completes the order, after
        which the rider either starts the next order or becomes idle.
        """
        while not self.route:
            order = self.current_order()
            if order is None:
                self.state = STATE_IDLE
                self.special_case = False
                return

            if order.status == STATUS_ASSIGNED:
                order.mark_delivering(_current_tick())
                self.state = STATE_DELIVERING
                self._record("arrived_at_merchant", order.id)
                self._plan_route_to(order.cus_pos)
            elif order.status == STATUS_DELIVERING:
                order.complete(_current_tick())
                self._record("delivered_to_customer", order.id)
                next_order = self.current_order()
                if next_order is None:
                    self.state = STATE_IDLE
                    self.special_case = False
                    return
                self.state = STATE_PICKING_UP
                self._record("accepted_order", next_order.id)
                self._plan_route_to(next_order.res_pos)
            else:
                return

    def _plan_route_to(self, target):
        """Plan a street route from the current position to ``target``."""
        target = (int(target[0]), int(target[1]))
        start = (self.x, self.y)
        self.route = _PLANNER.plan_route(start, target,
                                         self._occupied_positions())
        self.special_case = (target != start and
                             (target[0] == self.x or target[1] == self.y))

    def _occupied_positions(self):
        """Return the positions of all other riders as ``(x, y)`` tuples."""
        riders = globalvar.get_value("riders") or []
        return {(rider.x, rider.y) for rider in riders if rider is not self}

    # ------------------------------------------------------------------
    # Logging and serialisation
    # ------------------------------------------------------------------
    def _record(self, event, order_id):
        """Append an event entry to the rider log and return it."""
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
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event, order_id)
        return entry

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
        }

    def __repr__(self):
        return "Rider(id=%d, pos=(%d, %d), state=%s)" % (
            self.rider_id, self.x, self.y, self.state_name)
