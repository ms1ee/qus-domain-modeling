"""Rider model: state machine, movement along streets and order handling."""

import logging

import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_LABELS = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Initial attributes of a newly created rider (PRD sections 2.1 and 3.4).
# Riders start on a road point: the grid cell centre (450, 450) is not an
# integer hundred, so it is not a restaurant/customer location.
DEFAULT_SPEED = 10
DEFAULT_X = 450
DEFAULT_Y = 450


def _current_tick():
    """Return the current simulated tick."""
    return globalvar.get_value("tick", 0) or 0


class Rider:
    """A delivery rider who moves along streets and serves orders.

    State transitions:
        idle (0) -> picking up (1): an order is appended to ``orders`` and
            accepted on the rider's next ``move()``.
        picking up (1) -> delivering (2): the rider arrives at a restaurant
            and picks up the order.
        delivering (2) -> picking up (1) or idle (0): the delivery completes;
            the rider returns to picking up if other accepted orders remain,
            otherwise it becomes idle.

    Events recorded in ``log``: ``spawn``, ``accepted_order``,
    ``arrived_at_merchant``, ``delivered_to_customer``.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates on the map.
        speed: Movement speed in units per tick.
        state: Current state (0, 1 or 2).
        orders: All orders ever assigned, including completed history.
        special_case: True when a pickup or delivery happened in the last move.
        distance_travelled: Total units travelled since spawning.
        log: List of event dictionaries with keys ``time``, ``event``,
            ``order_id``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id, x=DEFAULT_X, y=DEFAULT_Y, speed=DEFAULT_SPEED):
        """Create a rider.

        Args:
            rider_id: Unique integer identifier.
            x: Initial x coordinate (defaults to the road point 450).
            y: Initial y coordinate (defaults to the road point 450).
            speed: Movement speed in units per tick (defaults to 10).
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.distance_travelled = 0
        self.log = []
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def location(self):
        """Alias of :attr:`position`."""
        return self.position

    @property
    def status(self):
        """Alias of :attr:`state` (0 idle, 1 picking up, 2 delivering)."""
        return self.state

    @property
    def state_label(self):
        """Return a human-readable label for the current state."""
        return STATE_LABELS.get(self.state, "unknown")

    def active_orders(self):
        """Return orders that are not yet completed."""
        return [order for order in self.orders if order.status != Order.COMPLETED]

    def completed_orders(self):
        """Return orders that have been delivered."""
        return [order for order in self.orders if order.status == Order.COMPLETED]

    def is_available(self):
        """Return True when the rider has no active orders."""
        return not self.active_orders()

    def _record(self, event, order_id):
        """Append an event entry to the rider's status-change log."""
        entry = {
            "time": _current_tick(),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %s event %s order %s", self.rider_id, event, order_id)

    def _update_state(self):
        """Derive the rider state from the statuses of its orders."""
        if any(order.status == Order.PICKED_UP for order in self.orders):
            self.state = STATE_DELIVERING
        elif any(order.status == Order.ACCEPTED for order in self.orders):
            self.state = STATE_PICKING_UP
        else:
            self.state = STATE_IDLE

    def accept_assigned_orders(self):
        """Accept every newly received order and move the rider to picking up.

        An order counts as newly received when it sits in ``orders`` while
        still ``pending`` (appended directly) or ``assigned`` (assigned via
        ``Order.assign_to``).

        Returns:
            Number of orders accepted in this call.
        """
        accepted = 0
        for order in self.orders:
            if order.status in (Order.PENDING, Order.ASSIGNED):
                if order.rider_id is None:
                    order.rider_id = self.rider_id
                if order.assigned_tick is None:
                    order.assigned_tick = _current_tick()
                order.accept(_current_tick())
                self._update_state()
                self._record("accepted_order", order.id)
                accepted += 1
        self._update_state()
        return accepted

    def _current_target(self):
        """Return the next destination, or None when there is nothing to do.

        Multi-destination optimisation: deliveries take priority, and among
        several pending stops the nearest one is visited first.
        """
        delivering = [o for o in self.orders if o.status == Order.PICKED_UP]
        if delivering:
            index = PathPlanner.nearest_index(
                self.position, [o.cus_pos for o in delivering])
            return delivering[index].cus_pos

        pickups = [o for o in self.orders if o.status == Order.ACCEPTED]
        if pickups:
            index = PathPlanner.nearest_index(
                self.position, [o.res_pos for o in pickups])
            return pickups[index].res_pos
        return None

    def _process_arrivals(self):
        """Handle pickups and deliveries that happen at the current position."""
        pos = self.position
        tick = _current_tick()

        for order in self.orders:
            if order.status == Order.ACCEPTED and order.res_pos == pos:
                order.mark_picked_up(tick)
                self._update_state()
                self._record("arrived_at_merchant", order.id)
                self.special_case = True

        for order in self.orders:
            if order.status == Order.PICKED_UP and order.cus_pos == pos:
                order.complete(tick)
                self._update_state()
                self._record("delivered_to_customer", order.id)
                self.special_case = True

        self._update_state()

    def move(self):
        """Advance the rider by one simulated tick.

        Steps performed:
            1. Accept newly received orders.
            2. Process arrivals at the current position.
            3. Move up to ``speed`` units along the street grid towards the
               next destination.
            4. Process arrivals at the new position and refresh the state.
        """
        self.special_case = False
        self.accept_assigned_orders()
        self._process_arrivals()

        target = self._current_target()
        if target is not None:
            x, y, moved = PathPlanner.next_position(
                self.x, self.y, target[0], target[1], self.speed)
            self.x, self.y = x, y
            self.distance_travelled += moved
            self._process_arrivals()

        self._update_state()
