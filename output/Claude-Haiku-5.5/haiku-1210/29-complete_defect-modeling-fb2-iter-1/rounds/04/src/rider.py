"""Rider model: state machine, street-based movement and status logs.

State machine:
    IDLE (0) -> PICKING_UP (1) when an order is accepted.
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant.
    DELIVERING (2) -> IDLE (0) on delivery to the customer.
"""

import logging

import globalvar
from config import CONFIG
from order_model import Order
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

_PLANNER = PathPlanner(prioritize_streets=True)


class Rider:
    """A delivery rider.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first one is the active order.
        special_case: True while travelling in a straight line to an
            aligned target (directly above, below, left or right).
        route: Remaining waypoints of the current leg.
        log: Status change records, each a dict with at least the keys
            "event" and "order_id".
    """

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider.

        Args:
            rider_id: Unique identifier.
            x: Starting X coordinate (defaults to configured spawn point).
            y: Starting Y coordinate (defaults to configured spawn point).
            speed: Speed in units per tick (defaults to configured value).

        Raises:
            ValueError: If the speed is not positive.
        """
        self.rider_id = rider_id
        self.x = CONFIG["spawn_x"] if x is None else x
        self.y = CONFIG["spawn_y"] if y is None else y
        self.speed = CONFIG["rider_speed"] if speed is None else speed
        if self.speed <= 0:
            raise ValueError("rider speed must be positive")
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.log = []
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current position as ``(x, y)``."""
        return (self.x, self.y)

    def _now(self):
        """Return the current simulated tick."""
        return globalvar.get_value("simulated_time", 0)

    def _record(self, event, order_id):
        """Append a status change entry to the rider's log.

        Args:
            event: Event name such as "accepted_order".
            order_id: Related order ID, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("R%d %s order=%s", self.rider_id, event, order_id)

    def _others_occupied(self):
        """Return the set of positions occupied by other riders."""
        riders = globalvar.get_value("riders") or []
        return {r.position for r in riders if r is not self}

    def _trail(self, order):
        """Append the current position to the order's visited path."""
        pos = self.position
        if not order.path_points or order.path_points[-1] != pos:
            order.path_points.append(pos)

    def reset_idle(self):
        """Force the rider back to a clean idle state (error recovery)."""
        self.state = STATE_IDLE
        self.route = []
        self.special_case = False

    def move(self):
        """Advance the rider by one tick.

        Starts the next queued order when idle, moves along the planned
        route by up to ``speed`` units, and processes stage transitions.

        Returns:
            List of Order objects completed during this tick.
        """
        completed = []
        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning("R%d had state %d without orders; resetting", self.rider_id, self.state)
                self.reset_idle()
            return completed

        order = self.orders[0]
        if self.state == STATE_IDLE:
            self._accept_order(order)
        self._advance(order, completed)
        return completed

    def _accept_order(self, order):
        """Begin the pickup leg for an order.

        Args:
            order: The order being accepted.
        """
        self.state = STATE_PICKING_UP
        order.set_status(Order.PICKING_UP)
        self._record("accepted_order", order.id)
        self._trail(order)
        occupied = self._others_occupied()
        route = _PLANNER.plan_route(self.position, [order.restaurant_pos], self.speed, occupied)
        self.route = list(route.waypoints)
        self.special_case = PathPlanner.is_aligned(self.position, order.restaurant_pos)

    def _advance(self, order, completed):
        """Consume this tick's movement budget along the route.

        Args:
            order: The active order.
            completed: List to which completed orders are appended.
        """
        budget = self.speed
        while self.route:
            target_x, target_y = self.route[0]
            dx = target_x - self.x
            dy = target_y - self.y
            if dx == 0 and dy == 0:
                self.route.pop(0)
                if not self.route:
                    done = self._on_stage_complete(order)
                    if done is not None:
                        completed.append(done)
                        break
                continue
            if budget <= 0:
                break
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            order.distance += step
            self._trail(order)

    def _on_stage_complete(self, order):
        """Handle arrival at the end of the current leg.

        Args:
            order: The active order.

        Returns:
            The order if delivery just finished, otherwise None.
        """
        if self.state == STATE_PICKING_UP:
            self._record("arrived_at_merchant", order.id)
            self.state = STATE_DELIVERING
            order.set_status(Order.DELIVERING)
            occupied = self._others_occupied()
            route = _PLANNER.plan_route(self.position, [order.customer_pos], self.speed, occupied)
            self.route = list(route.waypoints)
            self.special_case = PathPlanner.is_aligned(self.position, order.customer_pos)
            return None
        if self.state == STATE_DELIVERING:
            self._record("delivered_to_customer", order.id)
            order.mark_completed(self._now())
            if self.orders and self.orders[0] is order:
                self.orders.pop(0)
            elif order in self.orders:
                self.orders.remove(order)
            self.reset_idle()
            return order
        return None

    def describe(self):
        """Return a one-line human-readable description of the rider."""
        orders = ", ".join(f"#{o.id}" for o in self.orders) or "none"
        return (
            f"R{self.rider_id}: {STATE_NAMES.get(self.state, 'unknown'):<11} "
            f"pos=({self.x},{self.y}) speed={self.speed} orders=[{orders}]"
        )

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
            "log": list(self.log),
        }
