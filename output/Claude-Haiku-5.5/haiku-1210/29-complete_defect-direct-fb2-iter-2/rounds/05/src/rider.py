"""Rider model: state machine, grid movement and event logging.

Rider states:
    0 (STATE_IDLE): available for new orders.
    1 (STATE_PICKING_UP): en route to the restaurant.
    2 (STATE_DELIVERING): en route to the customer.

An order is assigned by appending it to ``rider.orders``. On the next tick the
rider accepts it, plans a continuous route restaurant -> customer, and follows
it one waypoint at a time at ``speed`` map units per tick. Movement always
follows streets (axis-aligned legs).
"""

import logging
from collections import deque

import globalvar
from config import DEFAULT_PARAMETERS
from path_planner import PathPlanner, cell_of

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}
DEFAULT_START_POSITION = (0, 0)
DEFAULT_SPEED = 10


def _current_tick():
    """Return the global simulation tick."""
    return globalvar.get_value("current_tick", 0)


def _runtime_config():
    """Return the active parameters merged over the defaults."""
    merged = dict(DEFAULT_PARAMETERS)
    merged.update(globalvar.get_value("config") or {})
    return merged


class Rider:
    """A delivery rider that moves on the street grid."""

    def __init__(self, rider_id, speed=DEFAULT_SPEED, start_pos=DEFAULT_START_POSITION):
        """Create a rider.

        Args:
            rider_id: Unique integer identifier.
            speed: Movement speed in map units per tick (default 10).
            start_pos: Starting ``(x, y)`` position, kept as given.

        Raises:
            ValueError: If the speed is not positive.
        """
        params = _runtime_config()
        self.rider_id = rider_id
        self.x = int(start_pos[0])
        self.y = int(start_pos[1])
        self.speed = int(speed)
        if self.speed <= 0:
            raise ValueError("rider speed must be positive")
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._route = deque()
        self._planner = PathPlanner(
            turn_penalty=params["turn_penalty"],
            occupied_penalty=params["occupied_penalty"],
        )
        self._log("spawn", None)
        logger.info("Rider %d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    @property
    def position(self):
        """Current position as a list ``[x, y]``."""
        return [self.x, self.y]

    @position.setter
    def position(self, value):
        """Set the current position from any two-element sequence."""
        self.x = int(value[0])
        self.y = int(value[1])

    @property
    def state_name(self):
        """Human readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def current_order(self):
        """The order currently being served, or None."""
        return self.orders[0] if self.orders else None

    @property
    def route(self):
        """Copy of the remaining waypoints."""
        return list(self._route)

    def _occupied_cells(self):
        """Return grid cells currently occupied by other riders."""
        riders = globalvar.get_value("riders") or []
        return frozenset(cell_of(r.x, r.y) for r in riders if r is not self)

    def plan_for(self, order):
        """Plan the route from the current position through restaurant and customer.

        If the rider is not on a cell center, the first leg moves along the
        street to the center of its cell (horizontal first, then vertical), so
        that every movement stays axis-aligned.

        Args:
            order: The order to serve.

        Returns:
            List of waypoints beginning at the rider's current position.
        """
        route = self._planner.plan_route(
            (self.x, self.y),
            [order.res_center, order.cus_center],
            self._occupied_cells(),
        )
        center_x, center_y = route[0]
        prefix = [(self.x, self.y)]
        if (self.x, self.y) != (center_x, center_y):
            corner = (center_x, self.y)
            if corner not in (prefix[-1], (center_x, center_y)):
                prefix.append(corner)
            prefix.append((center_x, center_y))
        return prefix + route[1:]

    def move(self):
        """Advance the rider by one tick.

        Handles order acceptance, state transitions, waypoint following and
        delivery completion.
        """
        if self.state != STATE_IDLE and not self.orders:
            logger.warning("Rider %d had no orders while %s; resetting",
                           self.rider_id, self.state_name)
            self.reset()

        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._accept_order()

        budget = self.speed
        while budget > 0 and self._route:
            target_x, target_y = self._route[0]
            dx = target_x - self.x
            dy = target_y - self.y
            distance = abs(dx) + abs(dy)
            if distance <= budget:
                self.x, self.y = target_x, target_y
                budget -= distance
                self._route.popleft()
                self._on_waypoint()
            else:
                step_x = min(abs(dx), budget)
                if step_x:
                    self.x += step_x if dx > 0 else -step_x
                budget -= step_x
                step_y = min(abs(dy), budget)
                if step_y:
                    self.y += step_y if dy > 0 else -step_y
                budget -= step_y

        if (self.state == STATE_DELIVERING and not self._route
                and self.orders and (self.x, self.y) == self.orders[0].cus_center):
            self._complete_delivery()

    def reset(self):
        """Return the rider to the idle state and clear its route."""
        self.state = STATE_IDLE
        self._route.clear()
        self.special_case = False

    def to_dict(self):
        """Return a JSON-serializable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
        }

    def _accept_order(self):
        """Accept the first queued order and start the pickup leg."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.set_status("picking_up")
        order.mark_started(_current_tick())
        self._route = deque(self.plan_for(order))
        # Special case: the restaurant lies directly above/below or beside the rider.
        self.special_case = self.x == order.res_center[0] or self.y == order.res_center[1]
        self._log("accepted_order", order)

    def _on_waypoint(self):
        """Handle arrival at a waypoint, detecting merchant and customer arrival."""
        if not self.orders:
            return
        order = self.orders[0]
        point = (self.x, self.y)
        if self.state == STATE_PICKING_UP and point == order.res_center:
            self.state = STATE_DELIVERING
            order.set_status("delivering")
            self._log("arrived_at_merchant", order)
        elif self.state == STATE_DELIVERING and point == order.cus_center:
            self._complete_delivery()

    def _complete_delivery(self):
        """Finish the current order and return to the idle state."""
        order = self.orders.pop(0)
        order.complete(_current_tick())
        self._log("delivered_to_customer", order)
        self.reset()

    def _log(self, event, order):
        """Append an entry to the rider's event log."""
        entry = {
            "event": event,
            "order_id": order.id if order is not None else None,
            "tick": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider %d %s order=%s at (%d, %d) tick=%d",
                    self.rider_id, event, entry["order_id"], self.x, self.y, entry["tick"])
