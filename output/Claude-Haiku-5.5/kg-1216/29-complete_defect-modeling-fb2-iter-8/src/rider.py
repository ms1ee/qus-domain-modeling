"""Rider model: movement, state transitions and event logging.

Rider states:
    0 = idle, 1 = picking up (en route to the restaurant),
    2 = delivering (en route to the customer).

Transitions:
    Idle (0) -> Picking up (1) when an order is accepted.
    Picking up (1) -> Delivering (2) on arrival at the merchant.
    Delivering (2) -> Idle (0) on delivery to the customer.

Position is stored in ``x`` and ``y``. It is also exposed as a tuple through
``position`` (with aliases ``pos``, ``location`` and ``coordinates``).
"""

import logging

from config import DEFAULT_CONFIG, current_config
from globalvar import get_value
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

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

# New riders spawn at the cell centre of grid cell (0, 0).
SPAWN_X = 50
SPAWN_Y = 50
DEFAULT_RIDER_SPEED = DEFAULT_CONFIG["rider_speed"]

_planner = PathPlanner()


def _current_tick():
    """Return the current simulated tick from the global store."""
    return int(get_value("current_tick", 0) or 0)


class Rider:
    """A delivery rider that moves along streets and carries orders."""

    def __init__(self, rider_id):
        """Create a rider at the spawn point and log the spawn event.

        Args:
            rider_id (int): Unique rider identifier.
        """
        self.rider_id = rider_id
        self.x = SPAWN_X
        self.y = SPAWN_Y
        cfg = current_config()
        self.speed = int(cfg.get("rider_speed", DEFAULT_RIDER_SPEED))
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.log = []
        self._record(EVENT_SPAWN, None)

    @property
    def position(self):
        """Return the current position as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    @position.setter
    def position(self, value):
        """Set the current position from an ``(x, y)`` pair."""
        self.x, self.y = int(value[0]), int(value[1])

    @property
    def pos(self):
        """Alias of :attr:`position`."""
        return self.position

    @pos.setter
    def pos(self, value):
        self.position = value

    @property
    def location(self):
        """Alias of :attr:`position`."""
        return self.position

    @location.setter
    def location(self, value):
        self.position = value

    @property
    def coordinates(self):
        """Alias of :attr:`position`."""
        return self.position

    @coordinates.setter
    def coordinates(self, value):
        self.position = value

    @property
    def state_name(self):
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self):
        """Advance the rider by one tick.

        Accepts a newly assigned order if idle, then moves up to ``speed``
        units along the planned route. Stop events are handled when reached.

        Returns:
            None
        """
        tick = _current_tick()
        if self.state == STATE_IDLE and self.orders:
            self._accept_next_order(tick)
        if not self.route:
            return

        budget = self.speed
        while budget > 0 and self.route:
            target_x, target_y, event, order_id = self.route[0]
            dx = target_x - self.x
            dy = target_y - self.y
            distance = abs(dx) + abs(dy)
            if distance <= budget:
                self.x, self.y = target_x, target_y
                budget -= distance
                self.route.pop(0)
                if event is not None:
                    self._on_stop(event, order_id, tick)
            else:
                if dx != 0:
                    step = min(budget, abs(dx))
                    self.x += step if dx > 0 else -step
                else:
                    step = min(budget, abs(dy))
                    self.y += step if dy > 0 else -step
                budget = 0

    def _on_stop(self, event, order_id, tick):
        """Handle arrival at a restaurant or customer.

        Args:
            event (str): Event name for the stop.
            order_id (int): Order associated with the stop.
            tick (int): Current simulated tick.

        Returns:
            None
        """
        order = self._find_order(order_id)
        if event == EVENT_ARRIVED:
            self.state = STATE_DELIVERING
            if order is not None:
                order.status = "delivering"
            self._record(EVENT_ARRIVED, order_id)
        elif event == EVENT_DELIVERED:
            self._record(EVENT_DELIVERED, order_id)
            if order is not None:
                order.complete(tick)
                self.orders.remove(order)
                logger.info("Rider %s completed order %s", self.rider_id, order_id)
            self.state = STATE_IDLE
            self.special_case = False
            if self.orders:
                self._accept_next_order(tick)

    def _accept_next_order(self, tick):
        """Accept the first queued order and plan the pickup and delivery route.

        Args:
            tick (int): Current simulated tick.

        Returns:
            None
        """
        if not self.orders:
            return
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        stops = [
            (order.restaurant_x, order.restaurant_y, EVENT_ARRIVED, order.id),
            (order.customer_x, order.customer_y, EVENT_DELIVERED, order.id),
        ]
        self.route = _planner.plan_stops((self.x, self.y), stops, self._occupied_positions())
        self.special_case = _planner.is_straight(
            (self.x, self.y), (order.restaurant_x, order.restaurant_y))
        self._record(EVENT_ACCEPTED, order.id)

    def _occupied_positions(self):
        """Return the positions of all other riders."""
        riders = get_value("riders") or []
        return [(r.x, r.y) for r in riders if r is not self]

    def _find_order(self, order_id):
        """Return the queued order with the given ID, or None."""
        for order in self.orders:
            if order.id == order_id:
                return order
        return None

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log.

        Args:
            event (str): Event name.
            order_id (int | None): Related order ID.

        Returns:
            None
        """
        entry = {
            "time": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "order_id": order_id,
            "event": event,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s event %s order %s", self.rider_id, event, order_id)

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider.

        Returns:
            dict: Rider attributes, assigned order IDs, and event log.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "log": list(self.log),
        }
