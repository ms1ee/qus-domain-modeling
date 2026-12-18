"""Rider model: state machine, movement and event logging.

State transitions:
    Idle (0) -> Picking Up (1) when an order appended to ``orders`` is accepted,
    Picking Up (1) -> Delivering (2) on arrival at the restaurant,
    Delivering (2) -> Idle (0) on arrival at the customer.

Each call to ``move()`` is one tick. Accepting an order uses the whole tick;
movement along the route starts on the following tick.
"""

import logging

from globalvar import (
    DEFAULT_SPEED,
    DELIVERY_FEE,
    STATE_DELIVERING,
    STATE_IDLE,
    STATE_NAMES,
    STATE_PICKING_UP,
    get_value,
    set_value,
)
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

# Order statuses that mean "waiting to be accepted by a rider".
_ACCEPTABLE_STATUSES = ("created", "assigned")


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current x coordinate.
        y (int): Current y coordinate.
        speed (int): Movement speed in units per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Assigned orders; ``orders[0]`` is the active
            order whenever the rider is not idle.
        special_case (bool): True when the rider is off the street grid.
        route (list[tuple[int, int]] | None): Pending waypoints, or None when
            the route for the current leg still has to be planned.
        log (list[dict]): Event history with keys "event", "order_id", "tick",
            "x", "y" and "state".
    """

    def __init__(self, rider_id):
        """Create a rider on a road point, idle and without orders.

        Args:
            rider_id (int): Unique identifier assigned by the system.
        """
        self.rider_id = rider_id
        self.x, self.y = PathPlanner.random_road_point(self._other_positions())
        self.speed = DEFAULT_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = None
        self.log = []
        self._refresh_special_case()
        self._record("spawn", None)
        logger.info("Rider %s spawned at (%s, %s) speed=%s",
                    rider_id, self.x, self.y, self.speed)

    @property
    def position(self):
        """tuple[int, int]: Current (x, y) position."""
        return (self.x, self.y)

    def move(self):
        """Advance the rider by one tick.

        If idle with a pending order, the tick is spent accepting it (state
        transition and log entry). Otherwise the rider moves along its route
        and handles arrival events.
        """
        if self.state == STATE_IDLE:
            pending = next((o for o in self.orders
                            if o.status in _ACCEPTABLE_STATUSES), None)
            if pending is None:
                return
            self._accept(pending)
            return

        if not self.orders:
            return

        order = self.orders[0]
        goal = order.res_pos if self.state == STATE_PICKING_UP else order.cus_pos
        if self.route is None:
            self.route = PathPlanner.plan(self.position, goal, self._other_positions())

        new_pos, self.route, _ = PathPlanner.advance(self.position, self.route, self.speed)
        self.x, self.y = new_pos
        self._refresh_special_case()

        if self.route:
            return  # still en route

        if self.state == STATE_PICKING_UP:
            self._arrive_at_merchant(order)
        else:
            self._deliver(order)

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider.

        Returns:
            dict: Rider attributes and the order identifiers.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES[self.state],
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "log": list(self.log),
        }

    def _accept(self, order):
        """Accept an order and start the pickup leg."""
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        if order.rider_id is None:
            order.rider_id = self.rider_id
        self.route = None
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self, order):
        """Handle arrival at the restaurant: start the delivery leg."""
        self.state = STATE_DELIVERING
        order.status = "delivering"
        self.route = None
        self._record("arrived_at_merchant", order.id)

    def _deliver(self, order):
        """Handle arrival at the customer: complete the order and go idle."""
        order.complete(get_value("tick", 0))
        if order in self.orders:
            self.orders.remove(order)
        set_value("funds", get_value("funds", 0) + DELIVERY_FEE)
        self._record("delivered_to_customer", order.id)
        self.state = STATE_IDLE
        self.route = None

    def _other_positions(self):
        """Return positions of all other riders in the system."""
        riders = get_value("riders", []) or []
        return [r.position for r in riders if r is not self]

    def _refresh_special_case(self):
        """Update the special_case flag based on the current position."""
        self.special_case = not PathPlanner.is_on_street(self.x, self.y)

    def _record(self, event, order_id):
        """Append an event entry to the rider log.

        Args:
            event (str): Event name.
            order_id (int | None): Related order identifier.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": get_value("tick", 0),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s", self.rider_id, entry)
