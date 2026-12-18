"""Rider entity: state machine, street-based movement and event logging."""

import logging

import globalvar
from config import (
    MAP_SIZE,
    MAX_LOG_ENTRIES,
    MAX_WAIT_TICKS,
    RIDER_STATE_DELIVERING,
    RIDER_STATE_IDLE,
    RIDER_STATE_NAMES,
    RIDER_STATE_PICKING_UP,
)
from grid_map import is_cell_center_point
from order_model import (
    ORDER_STATUS_ASSIGNED,
    ORDER_STATUS_DELIVERING,
    ORDER_STATUS_PICKING_UP,
    Order,
)
from path_planner import PathPlanner

LOGGER = logging.getLogger(__name__)

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"
EVENT_RECOVERED = "recovered"

DEFAULT_SPEED = 10  # units per tick; divides the 50-unit lattice evenly

_PLANNER = PathPlanner()
# Interior mid-block street points: exactly one coordinate lies on a grid
# line, the other is not a grid line, and both stay strictly inside the map
# so the rider never starts on the boundary edge or on a restaurant/customer
# cell centre.
_START_ROADS = [
    point for point in _PLANNER.grid.road_points()
    if 0 < point[0] < MAP_SIZE and 0 < point[1] < MAP_SIZE
    and (point[0] % _PLANNER.cell_size == 0) != (point[1] % _PLANNER.cell_size == 0)
]


def _sign(value):
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


def _default_position(rider_id):
    """Return a deterministic interior road position for a rider.

    Args:
        rider_id: Rider identifier used to spread riders across the map.

    Returns:
        tuple[int, int]: An interior road point that is not a restaurant/customer spot.
    """
    return _START_ROADS[(int(rider_id) * 13) % len(_START_ROADS)]


class Rider:
    """A delivery rider that moves along streets and processes orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current integer position.
        speed: Movement budget in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the one being served.
        special_case: True while waiting for a conflict or in the final
            approach into a restaurant/customer cell.
        route: Remaining waypoints for the current leg.
        log: Chronological status-change records.
    """

    def __init__(self, rider_id, position=None, speed=None):
        """Create a rider on an interior street.

        Args:
            rider_id: Unique integer identifier.
            position: Optional starting road point; a deterministic
                interior mid-block road point is used when omitted.
            speed: Optional speed in units per tick; ``DEFAULT_SPEED`` when omitted.
        """
        self.rider_id = int(rider_id)
        if position is None:
            position = _default_position(self.rider_id)
        self.x = int(position[0])
        self.y = int(position[1])
        self.speed = int(speed) if speed else DEFAULT_SPEED
        self.state = RIDER_STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.wait_ticks = 0
        self.log = []
        self._log_event(EVENT_SPAWN, None)

    @property
    def position(self):
        """Return the current position as ``(x, y)``."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Return a human-readable state name."""
        return RIDER_STATE_NAMES.get(self.state, "unknown")

    def current_order(self):
        """Return the order being served, or None when no order is assigned."""
        return self.orders[0] if self.orders else None

    def _current_tick(self):
        """Return the global simulation tick."""
        return int(globalvar.get_value("current_tick", 0) or 0)

    def _log_event(self, event, order_id):
        """Append a status-change record to the rider log.

        Args:
            event: Event name (see module constants).
            order_id: Related order ID or None.
        """
        self.log.append({
            "tick": self._current_tick(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]

    def _blocked(self, next_x, next_y):
        """Return True when another rider occupies the next waypoint.

        Args:
            next_x: Waypoint x.
            next_y: Waypoint y.

        Returns:
            bool: Conflict flag.
        """
        for other in globalvar.get_value("riders") or []:
            if other is not self and other.x == next_x and other.y == next_y:
                return True
        return False

    def _accept(self, order):
        """Accept an order: switch to picking up and plan the route to the restaurant.

        Args:
            order: The order to serve.
        """
        self.state = RIDER_STATE_PICKING_UP
        order.status = ORDER_STATUS_PICKING_UP
        self.special_case = False
        self.route = _PLANNER.plan_route(self.position, order.restaurant_pos)
        self._log_event(EVENT_ACCEPTED, order.id)

    def _arrive_merchant(self, order):
        """Handle arrival at the restaurant and plan the leg to the customer.

        Args:
            order: The order being picked up.
        """
        self.state = RIDER_STATE_DELIVERING
        order.mark_picked_up(self._current_tick())
        self.special_case = False
        self.route = _PLANNER.plan_route(self.position, order.customer_pos)
        self._log_event(EVENT_ARRIVED_MERCHANT, order.id)

    def _complete(self, order):
        """Finish delivery, release the rider and record the order metrics.

        Args:
            order: The delivered order.

        Returns:
            Order: The completed order.
        """
        order.mark_completed(self._current_tick())
        if order in self.orders:
            self.orders.remove(order)
        self.state = RIDER_STATE_IDLE
        self.route = []
        self.special_case = False
        self.wait_ticks = 0
        self._log_event(EVENT_DELIVERED, order.id)
        return order

    def _advance(self):
        """Move up to ``speed`` units along the current route.

        The rider waits (up to ``MAX_WAIT_TICKS``) when the next waypoint is
        occupied by another rider, which prevents overlapping deadlocks.
        """
        budget = self.speed
        while budget > 0 and self.route:
            next_x, next_y = self.route[0]
            if self._blocked(next_x, next_y):
                if self.wait_ticks < MAX_WAIT_TICKS:
                    self.wait_ticks += 1
                    self.special_case = True
                    return
                LOGGER.debug("Rider %s proceeding through congestion.", self.rider_id)
            self.wait_ticks = 0
            dx = next_x - self.x
            dy = next_y - self.y
            distance = abs(dx) + abs(dy)
            if distance <= budget:
                self.x, self.y = next_x, next_y
                budget -= distance
                self.route.pop(0)
                continue
            step_x = min(abs(dx), budget)
            self.x += _sign(dx) * step_x
            budget -= step_x
            step_y = min(abs(dy), budget)
            self.y += _sign(dy) * step_y
            budget -= step_y
        self.special_case = bool(self.route) and is_cell_center_point(*self.route[0])

    def move(self):
        """Advance the rider by one tick, applying state transitions.

        Returns:
            list[Order]: Orders completed during this tick.
        """
        completed = []
        order = self.current_order()
        if self.state == RIDER_STATE_IDLE:
            if order is None:
                return completed
            self._accept(order)

        if self.route:
            self._advance()
            if self.route:
                return completed

        order = self.current_order()
        if order is None:
            self.state = RIDER_STATE_IDLE
            return completed
        if self.state == RIDER_STATE_PICKING_UP:
            self._arrive_merchant(order)
        elif self.state == RIDER_STATE_DELIVERING:
            completed.append(self._complete(order))
        return completed

    def reset_after_error(self):
        """Recover from an unexpected failure by returning to a safe state.

        Orders in progress are re-queued as assigned so they are picked up again.
        """
        self.state = RIDER_STATE_IDLE
        self.route = []
        self.special_case = False
        self.wait_ticks = 0
        for order in self.orders:
            if order.status in (ORDER_STATUS_PICKING_UP, ORDER_STATUS_DELIVERING):
                order.status = ORDER_STATUS_ASSIGNED
        self._log_event(EVENT_RECOVERED, None)

    def to_dict(self):
        """Serialize the rider to a JSON-compatible dictionary.

        Returns:
            dict: Rider snapshot including orders and log.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "wait_ticks": self.wait_ticks,
            "route": [list(point) for point in self.route],
            "orders": [order.to_dict() for order in self.orders],
            "log": [dict(entry) for entry in self.log],
        }

    @classmethod
    def from_dict(cls, data):
        """Rebuild a rider from :meth:`to_dict` output.

        Args:
            data: Dictionary produced by :meth:`to_dict`.

        Returns:
            Rider: Restored rider.
        """
        rider = cls(data["rider_id"], position=(data["x"], data["y"]), speed=data["speed"])
        rider.log = [dict(entry) for entry in data.get("log", [])]
        rider.state = int(data.get("state", RIDER_STATE_IDLE))
        rider.special_case = bool(data.get("special_case", False))
        rider.wait_ticks = int(data.get("wait_ticks", 0))
        rider.route = [tuple(point) for point in data.get("route", [])]
        rider.orders = [Order.from_dict(item) for item in data.get("orders", [])]
        return rider
