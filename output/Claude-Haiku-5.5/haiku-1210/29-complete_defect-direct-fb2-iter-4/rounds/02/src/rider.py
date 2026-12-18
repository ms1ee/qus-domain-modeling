"""Rider model: state machine, movement and order execution log.

Rider states:
    0 (IDLE)        - available for new orders
    1 (PICKING_UP)  - en route to the restaurant
    2 (DELIVERING)  - en route to the customer
"""

import logging

import config
import globalvar
from path_planner import PathPlanner

LOGGER = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves on the grid and executes orders."""

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider in the idle state.

        Args:
            rider_id: Unique integer identifier.
            x: Optional start x coordinate (defaults to the hub).
            y: Optional start y coordinate (defaults to the hub).
            speed: Optional speed in units per tick (defaults to config).
        """
        self.rider_id = int(rider_id)
        self.x = config.get_param("hub_x") if x is None else int(x)
        self.y = config.get_param("hub_y") if y is None else int(y)
        self.speed = (
            config.get_param("rider_speed") if speed is None else int(speed)
        )
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.distance_travelled = 0
        self.log = []
        self._record("spawn", None)

    def position(self):
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @staticmethod
    def _current_tick():
        """Return the current simulated tick."""
        return globalvar.get_value("tick") or 0

    def _record(self, event, order_id):
        """Append a status change to the rider log.

        Args:
            event: One of spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer.
            order_id: Related order ID or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "tick": self._current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        LOGGER.info(
            "tick=%s rider=%s event=%s order=%s",
            entry["tick"], self.rider_id, event, order_id,
        )

    def move(self):
        """Advance the rider by one tick.

        State transitions and their log entries happen here:
        * Idle -> Picking up when an order is present (accepted_order).
        * Picking up -> Delivering on arrival at the restaurant
          (arrived_at_merchant).
        * Delivering -> Idle on delivery to the customer
          (delivered_to_customer).
        """
        if not self.orders:
            if self.state != IDLE:
                self.state = IDLE
            self.route = []
            return

        order = self.orders[0]
        if self.state == IDLE:
            self.state = PICKING_UP
            self.route = []
            order.status = "picking_up"
            self._record("accepted_order", order.id)

        target = (
            order.restaurant_point if self.state == PICKING_UP
            else order.customer_point
        )
        if self.position() == target:
            self._arrive(order)
            return

        if not self.route:
            self.route = _PLANNER.plan(self.position(), target)
            self.special_case = PathPlanner.is_straight(self.position(), target)

        self._advance()
        if self.position() == target:
            self._arrive(order)

    def _advance(self):
        """Move along the planned route using at most ``speed`` units."""
        remaining = self.speed
        while remaining > 0 and self.route:
            wx, wy = self.route[0]
            if self.x != wx:
                step = min(remaining, abs(wx - self.x))
                self.x += step if wx > self.x else -step
            elif self.y != wy:
                step = min(remaining, abs(wy - self.y))
                self.y += step if wy > self.y else -step
            else:
                self.route.pop(0)
                continue
            remaining -= step
            self.distance_travelled += step
            if (self.x, self.y) == (wx, wy):
                self.route.pop(0)

    def _arrive(self, order):
        """Handle arrival at the current target (restaurant or customer).

        Args:
            order: The order currently being executed.
        """
        tick = self._current_tick()
        if self.state == PICKING_UP:
            self.state = DELIVERING
            self.route = []
            self.special_case = False
            order.mark_picked_up(tick)
            self._record("arrived_at_merchant", order.id)
            return

        order.complete(tick)
        fuel = order.distance // config.get_param("fuel_divisor")
        funds = globalvar.get_value("funds") or 0
        globalvar.set_value("funds", funds - fuel)
        self._record("delivered_to_customer", order.id)
        if self.orders and self.orders[0] is order:
            self.orders.pop(0)
        self.route = []
        self.special_case = False
        self.state = IDLE

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }
