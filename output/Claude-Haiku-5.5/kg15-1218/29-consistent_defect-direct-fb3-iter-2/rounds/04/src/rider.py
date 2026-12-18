"""Rider entity: state machine, movement along streets and event logging.

State machine (enum values):
    0 = idle            (available for new orders)
    1 = picking up      (en route to the restaurant)
    2 = delivering      (en route to the customer)

Transitions:
    idle -> picking up        when an order is assigned (accepted_order)
    picking up -> delivering  on reaching the restaurant (arrived_at_merchant)
    delivering -> picking up  on delivery when more orders remain
    delivering -> idle        on delivery when no orders remain
                              (delivered_to_customer)

An order is assigned to a rider by appending it to ``rider.orders``. Any
order still in the ``pending`` status inside ``rider.orders`` is adopted
by the rider on the next tick.
"""

import logging

from globalvar import get_value
from order_model import (ACTIVE_STATUSES, STATUS_ASSIGNED, STATUS_DELIVERING,
                         STATUS_PENDING, STATUS_PICKING_UP)
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

# Initial attributes from PRD section 2.1: location (400, 400), speed 10.
RIDER_SPEED = 10
# Movement speed fixed at 20 units/tick by PRD section 2.2.
RIDER_MOVE_SPEED = 20
START_POSITION = (400, 400)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Speed attribute in units per tick (10 at spawn).
        state: Current state enum (0, 1 or 2).
        orders: All orders ever assigned to this rider (history included).
        special_case: True while the rider is directly above or below its
            current target.
        log: List of event dictionaries with keys ``event``, ``order_id``,
            ``tick``, ``rider_id``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id, log_spawn=False):
        """Create a rider at the default start position.

        Args:
            rider_id: Unique integer identifier.
            log_spawn: If True, record the ``spawn`` event immediately.
                The system passes True when it recruits a rider.
        """
        self.rider_id = rider_id
        self.x, self.y = START_POSITION
        self.speed = RIDER_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        if log_spawn:
            self._record(EVENT_SPAWN, None)

    @property
    def position(self):
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def pos(self):
        """Current ``(x, y)`` position (alias of ``position``)."""
        return (self.x, self.y)

    @property
    def location(self):
        """Current ``(x, y)`` location (alias of ``position``)."""
        return (self.x, self.y)

    def get_position(self):
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    def get_location(self):
        """Return the current ``(x, y)`` location."""
        return (self.x, self.y)

    def active_orders(self):
        """Return orders assigned to this rider but not yet delivered.

        Orders appended to ``orders`` that are still ``pending`` count as
        assigned to this rider.
        """
        return [o for o in self.orders
                if o.status in ACTIVE_STATUSES or o.status == STATUS_PENDING]

    def _adopt_pending(self):
        """Bind any appended-but-unbound orders to this rider."""
        for order in self.orders:
            if order.status == STATUS_PENDING:
                order.assign_to(self.rider_id)

    def _select_order(self):
        """Choose the order the rider should currently work on.

        Priority: the order being delivered, then the order being picked up,
        then the assigned order whose restaurant is nearest to the rider
        (multi-destination greedy ordering).

        Returns:
            An Order, or None if the rider has no active orders.
        """
        self._adopt_pending()
        active = self.active_orders()
        for status in (STATUS_DELIVERING, STATUS_PICKING_UP):
            for order in active:
                if order.status == status:
                    return order
        assigned = [o for o in active if o.status == STATUS_ASSIGNED]
        if not assigned:
            return None
        index = PathPlanner.nearest_index(self.position,
                                          [o.res_pos for o in assigned])
        return assigned[index]

    def move(self):
        """Advance the rider by one tick.

        Performs movement toward the current target and applies any state
        transitions that happen on arrival. Log entries are created for
        order acceptance, arrival at the restaurant and delivery.
        """
        tick = self._tick()
        order = self._select_order()
        if order is None:
            self.state = STATE_IDLE
            self.special_case = False
            return

        if order.status == STATUS_ASSIGNED:
            order.status = STATUS_PICKING_UP
            if not order.route:
                order.route.append(self.position)
            self._record(EVENT_ACCEPTED, order.id, tick)

        if order.status == STATUS_PICKING_UP:
            self.state = STATE_PICKING_UP
            target = order.res_pos
        else:
            self.state = STATE_DELIVERING
            target = order.cus_pos

        self._step_towards(target, order)

        if self.position == target:
            if order.status == STATUS_PICKING_UP:
                order.status = STATUS_DELIVERING
                self.state = STATE_DELIVERING
                self._record(EVENT_ARRIVED, order.id, tick)
            else:
                self._complete(order, tick)

    def _step_towards(self, target, order):
        """Move one tick toward ``target`` along streets and log the route."""
        new_x, new_y = PathPlanner.next_position(
            self.x, self.y, target[0], target[1], RIDER_MOVE_SPEED)
        if (new_x, new_y) != self.position:
            self.x, self.y = new_x, new_y
            order.route.append((new_x, new_y))
        self.special_case = self.x == target[0] and self.y != target[1]

    def _complete(self, order, tick):
        """Finish an order and transition to the next state."""
        order.complete(tick)
        self._record(EVENT_DELIVERED, order.id, tick)
        self.special_case = False
        self.state = STATE_PICKING_UP if self.active_orders() else STATE_IDLE
        logger.info("Rider %s delivered order %s at tick %s",
                    self.rider_id, order.id, tick)

    def _tick(self):
        """Return the current simulated time."""
        return get_value("tick", 0)

    def _record(self, event, order_id, tick=None):
        """Append an event entry to the rider's log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self._tick() if tick is None else tick,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s", self.rider_id, entry)
