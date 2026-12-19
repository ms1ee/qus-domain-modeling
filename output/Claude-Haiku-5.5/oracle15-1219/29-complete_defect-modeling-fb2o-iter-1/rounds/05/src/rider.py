"""Rider model: state machine, route movement, and per-rider event log."""

import logging

import globalvar
from order_model import (
    ORDER_ASSIGNED,
    ORDER_COMPLETED,
    ORDER_DELIVERING,
    ORDER_PENDING,
    ORDER_PICKING_UP,
)
from path_planner import PathPlanner, manhattan

logger = logging.getLogger(__name__)

RIDER_IDLE = 0
RIDER_PICKING_UP = 1
RIDER_DELIVERING = 2

STATE_NAMES = {
    RIDER_IDLE: "idle",
    RIDER_PICKING_UP: "picking up",
    RIDER_DELIVERING: "delivering",
}

START_X = 400
START_Y = 400
DEFAULT_SPEED = 10


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Orders currently assigned to this rider. A delivered order
            is released from this list once it is completed.
        special_case: True while travelling a straight, direct route.
        log: List of dict entries describing key status changes. Each entry
            has the keys "time", "event", "order_id", "rider_id", "x", "y",
            and "state".
        path: Remaining waypoints of the current route.
        destination_kind: "restaurant", "customer", or None.
        current_order: Order currently being served, or None.
    """

    def __init__(self, rider_id, x=START_X, y=START_Y, speed=None,
                 planner=None):
        """Create a rider and record the ``spawn`` event.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate.
            y: Initial y coordinate.
            speed: Movement speed; defaults to the configured speed.
            planner: Optional shared PathPlanner.
        """
        self.rider_id = rider_id
        self.x = x
        self.y = y
        if speed is None:
            speed = globalvar.get_config("default_speed", DEFAULT_SPEED)
        self.speed = int(speed)
        self.state = RIDER_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.path = []
        self.destination_kind = None
        self.current_order = None
        self.planner = planner or PathPlanner()
        self._record("spawn")

    @property
    def position(self):
        """Current position as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    @property
    def pos(self):
        """Alias of ``position``."""
        return self.position

    @property
    def location(self):
        """Alias of ``position``."""
        return self.position

    def _record(self, event, order_id=None):
        """Append an entry to the rider log.

        Args:
            event: Event name.
            order_id: Related order id or None.
        """
        self.log.append({
            "time": int(globalvar.get_value("simulated_time") or 0),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def active_order_count(self):
        """Return the number of orders not yet completed."""
        return sum(1 for order in self.orders
                   if order.status != ORDER_COMPLETED)

    def add_order(self, order):
        """Assign an order to this rider by appending it to ``orders``.

        The state transition (idle -> picking up) happens on the next
        ``move()`` call.

        Args:
            order: Order object to assign.
        """
        self.orders.append(order)
        order.assign_to(self.rider_id)

    def _pending_orders(self):
        """Return orders in ``orders`` that have not been started yet.

        Orders appended directly to ``orders`` may still carry the
        ``pending`` status, so both pending and assigned orders qualify.
        """
        return [o for o in self.orders
                if o.status in (ORDER_PENDING, ORDER_ASSIGNED)]

    def _sync_state(self):
        """Start the next pending order when the rider is idle.

        Multi-destination optimisation: among pending orders the one with the
        closest restaurant is served first.
        """
        if self.state != RIDER_IDLE or self.current_order is not None:
            return
        pending = self._pending_orders()
        if not pending:
            return
        order = min(
            pending,
            key=lambda o: manhattan((self.x, self.y),
                                    (o.restaurant_x, o.restaurant_y)),
        )
        if order.rider_id is None:
            order.assign_to(self.rider_id)
        self.current_order = order
        order.status = ORDER_PICKING_UP
        self.state = RIDER_PICKING_UP
        self._record("accepted_order", order.id)
        self._plan(order.restaurant_x, order.restaurant_y, "restaurant")

    def _plan(self, target_x, target_y, kind):
        """Compute a route from the current position to a target.

        Args:
            target_x: Target x coordinate.
            target_y: Target y coordinate.
            kind: "restaurant" or "customer".
        """
        self.path = self.planner.plan_route((self.x, self.y),
                                            (target_x, target_y))
        self.special_case = self.x == target_x or self.y == target_y
        self.destination_kind = kind

    def _step(self, target_x, target_y, budget):
        """Move towards one waypoint using at most ``budget`` units.

        Horizontal movement is done before vertical movement.

        Args:
            target_x: Waypoint x coordinate.
            target_y: Waypoint y coordinate.
            budget: Maximum units to travel.

        Returns:
            Number of units actually travelled.
        """
        moved = 0
        dx = target_x - self.x
        dy = target_y - self.y
        if dx:
            step = min(budget, abs(dx))
            self.x += step if dx > 0 else -step
            moved += step
            budget -= step
        if dy and budget > 0:
            step = min(budget, abs(dy))
            self.y += step if dy > 0 else -step
            moved += step
        return moved

    def _advance(self, budget):
        """Travel along the current path using ``budget`` units.

        Arrival at the end of the path triggers the state transition.

        Args:
            budget: Units of movement available this tick.
        """
        while budget > 0 and self.path:
            target_x, target_y = self.path[0]
            used = self._step(target_x, target_y, budget)
            budget -= used
            if (self.x, self.y) != (target_x, target_y):
                break
            self.path.pop(0)
        if not self.path and self.state != RIDER_IDLE:
            self._arrive()

    def _arrive(self):
        """Handle arrival at the current destination.

        * Picking up -> arrived at merchant, switch to delivering.
        * Delivering -> delivered to customer, complete the order, release
          it from the rider, and go idle.
        """
        order = self.current_order
        if order is None:
            logger.warning("Rider %s had no current order; resetting.",
                           self.rider_id)
            self.state = RIDER_IDLE
            self.path = []
            return
        if self.state == RIDER_PICKING_UP:
            order.status = ORDER_DELIVERING
            self.state = RIDER_DELIVERING
            self._record("arrived_at_merchant", order.id)
            self._plan(order.customer_x, order.customer_y, "customer")
        elif self.state == RIDER_DELIVERING:
            order.complete()
            self._record("delivered_to_customer", order.id)
            if order in self.orders:
                self.orders.remove(order)
            self.state = RIDER_IDLE
            self.current_order = None
            self.destination_kind = None
            self.path = []

    def move(self):
        """Advance the rider by one tick.

        Starts pending orders when idle, moves along the route using the
        rider speed, and applies state transitions on arrival.
        """
        self._sync_state()
        if self.state == RIDER_IDLE:
            return
        self._advance(self.speed)

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider.

        Returns:
            Dictionary with the rider attributes.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
        }


def create_rider():
    """Create a new idle rider with an auto-incremented id.

    The rider is appended to the global rider list.

    Returns:
        The newly created Rider.
    """
    new_id = int(globalvar.get_value("rider_id_counter") or 0) + 1
    globalvar.set_value("rider_id_counter", new_id)
    rider = Rider(new_id)
    globalvar.get_value("riders").append(rider)
    logger.info("Recruited rider #%d", new_id)
    return rider
