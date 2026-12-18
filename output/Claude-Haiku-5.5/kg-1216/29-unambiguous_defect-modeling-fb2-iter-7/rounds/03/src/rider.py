"""Rider model: position, status, order queue, and movement.

Rider states:
    0 - idle (available for new orders)
    1 - picking up (travelling to the restaurant)
    2 - delivering (travelling to the customer)
"""

import logging

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "Idle",
    STATE_PICKING_UP: "Picking up",
    STATE_DELIVERING: "Delivering",
}

_planner = PathPlanner()


def spawn_point_for(rider_id):
    """Choose a starting point for a new rider.

    Points at integer hundreds are restaurant/customer locations. Riders
    spawn at grid cell centers, computed with the PRD formula
    ``center = (grid // 100) * 100 + 50``. Cell centers are never locations
    and are reached from the street network by a single access step.

    Args:
        rider_id: Identifier of the rider being created.

    Returns:
        Tuple ``(x, y)`` of a grid cell center inside the 800x800 map.
    """
    index = (int(rider_id) - 1) % 64
    col = index % 8
    row = index // 8
    return (col * 100) // 100 * 100 + 50, row * 100 + 50


def _current_tick():
    """Return the current simulated tick from the global store."""
    return globalvar.get_value("current_tick") or 0


def _base_speed():
    """Return the configured rider speed in units per tick."""
    settings = globalvar.get_value("settings") or config.DEFAULT_SETTINGS
    return int(settings.get("base_rider_speed",
                            config.DEFAULT_SETTINGS["base_rider_speed"]))


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current X coordinate.
        y: Current Y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (0 idle, 1 picking up, 2 delivering).
        orders: Queue of assigned orders; the first is the active order.
        special_case: True while on a straight run or at a stop.
        route: Remaining waypoints toward the current target.
        route_target: Point the current route leads to, or None.
        distance_travelled: Total units moved since creation.
        log: List of status-change dictionaries.
    """

    def __init__(self, rider_id):
        """Create a rider at a suitable starting location.

        Args:
            rider_id: Unique identifier for the rider.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = spawn_point_for(self.rider_id)
        self.speed = _base_speed()
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.route_target = None
        self.distance_travelled = 0
        self.log = []
        self._record("spawn", None)

    @property
    def position(self):
        """Current position as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "Unknown")

    @property
    def current_order(self):
        """The order being served, or None if the queue is empty."""
        return self.orders[0] if self.orders else None

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log.

        Args:
            event: Event name such as ``"accepted_order"``.
            order_id: Related order identifier, or None.

        Returns:
            The created log entry dictionary.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        return entry

    def clear_route(self):
        """Discard the current planned route."""
        self.route = []
        self.route_target = None

    def _plan_to(self, target):
        """Plan a route from the current position to a target.

        Args:
            target: Destination point ``(x, y)``.
        """
        self.route = _planner.plan(self.position, target)
        self.route_target = target
        self.special_case = _planner.is_straight(self.position, target)

    def _advance(self):
        """Move along the planned route by up to ``speed`` units."""
        budget = self.speed
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            dx = tx - self.x
            dy = ty - self.y
            needed = abs(dx) + abs(dy)
            if needed <= budget:
                self.x, self.y = tx, ty
                budget -= needed
                self.distance_travelled += needed
                self.route.pop(0)
                continue
            if dx != 0:
                step = min(abs(dx), budget)
                self.x += step if dx > 0 else -step
            else:
                step = min(abs(dy), budget)
                self.y += step if dy > 0 else -step
            budget -= step
            self.distance_travelled += step

    def _handle_arrival(self, order):
        """Process arrival at the current target.

        Args:
            order: The active order.

        Returns:
            List of event entries generated by the transition.
        """
        events = []
        self.clear_route()
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self.special_case = True
            events.append(self._record("arrived_at_merchant", order.id))
        else:
            order.complete(_current_tick())
            self.orders.pop(0)
            self.special_case = True
            events.append(self._record("delivered_to_customer", order.id))
            if self.orders:
                self.state = STATE_PICKING_UP
                self.orders[0].status = "picking_up"
            else:
                self.state = STATE_IDLE
                self.special_case = False
        return events

    def move(self):
        """Advance the rider by one tick.

        Handles idle-to-picking-up transitions, movement along streets, and
        arrival at the restaurant or customer.

        Returns:
            List of event dictionaries produced during this tick.
        """
        events = []
        if self.state == STATE_IDLE:
            if not self.orders:
                return events
            self.state = STATE_PICKING_UP
            self.orders[0].status = "picking_up"
            events.append(self._record("accepted_order",
                                       self.orders[0].id))

        order = self.current_order
        if order is None:
            logger.warning("Rider %s busy without orders; resetting",
                           self.rider_id)
            self.state = STATE_IDLE
            self.clear_route()
            return events

        target = (order.restaurant if self.state == STATE_PICKING_UP
                  else order.customer)
        if self.position != target:
            if self.route_target != target or not self.route:
                self._plan_to(target)
            self._advance()
        if self.position == target:
            events.extend(self._handle_arrival(order))
        return events

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider.

        Returns:
            Dictionary describing the rider and its order IDs.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }
