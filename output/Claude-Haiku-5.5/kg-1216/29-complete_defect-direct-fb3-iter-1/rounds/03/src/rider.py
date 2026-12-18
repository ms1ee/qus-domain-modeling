"""Rider entity: state machine, movement and event logging.

State machine:
    0 idle       -> 1 picking up  when an order is accepted (queue head)
    1 picking up -> 2 delivering  when the restaurant is reached
    2 delivering -> 0 idle        when the customer is reached

Each call to ``move()`` advances the rider by one tick. Transitions and their
log entries happen inside ``move()``.
"""

import logging

import config
import globalvar
import grid
import order_model
from path_planner import (
    EVENT_ARRIVED_MERCHANT,
    EVENT_DELIVERED_CUSTOMER,
    PathPlanner,
)

LOGGER = logging.getLogger("dispatch.rider")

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
EVENT_ARRIVED = EVENT_ARRIVED_MERCHANT
EVENT_DELIVERED = EVENT_DELIVERED_CUSTOMER

# Default spawn position of a newly created rider: the map centre, which lies
# on a street intersection of the 100-unit grid.
DEPOT = (400, 400)


class Rider:
    """A delivery rider that moves on the grid and serves queued orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units.
        speed: Movement speed in units per tick.
        state: Integer enum 0 (idle), 1 (picking up), 2 (delivering).
        orders: Assigned orders; the head is the order being served.
        special_case: True while the rider is aligned with the restaurant
            (same row or column), i.e. the straight-line special case.
        log: List of dict entries with keys "event" and "order_id" (plus
            "time", "rider_id", "x", "y", "state").
        distance_traveled: Total units moved so far.
    """

    def __init__(self, rider_id, x=DEPOT[0], y=DEPOT[1], speed=None):
        """Create a rider and record its spawn event.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (0-800), default map centre.
            y: Initial y coordinate (0-800), default map centre.
            speed: Units per tick; defaults to the configured rider speed.

        Raises:
            ValueError: If the speed or position is invalid.
        """
        if speed is None:
            speed = config.get_param("rider_speed")
        if not isinstance(speed, int) or isinstance(speed, bool) or speed <= 0:
            raise ValueError("rider speed must be a positive integer")
        grid.validate_coordinate(x, "x")
        grid.validate_coordinate(y, "y")

        self.rider_id = int(rider_id)
        self.x = x
        self.y = y
        self.speed = speed
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.distance_traveled = 0
        self._active_order = None
        self._waypoints = []
        self._record(EVENT_SPAWN, None)

    @property
    def position(self):
        """Return the current position as a tuple ``(x, y)``."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Return a human readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self):
        """Advance the rider by one tick.

        If the rider is idle and has queued orders, the head order is accepted
        (state becomes picking up). Then the rider moves up to ``speed`` units
        along its planned route, triggering arrival events as waypoints are
        reached.
        """
        if self._active_order is None and self.orders:
            self._accept(self.orders[0])
        if self._active_order is not None:
            self._advance()

    def plan_route_for(self, order):
        """Return the route this rider would follow for ``order``.

        The route starts at the rider's current position and does not change
        the rider's state.

        Args:
            order: Order to plan.

        Returns:
            List of ``(x, y, event)`` waypoints.
        """
        return PathPlanner.plan_order_route(
            self.position,
            order.res_pos,
            order.cus_pos,
            self._occupied_points(),
        )

    def check_consistency(self, repair=True):
        """Check internal state and optionally repair inconsistencies.

        Args:
            repair: When True, fix any problems found.

        Returns:
            List of human readable issue descriptions.
        """
        issues = []
        for order in list(self.orders):
            if order.status == order_model.STATUS_COMPLETED:
                issues.append(
                    f"rider #{self.rider_id} still holds completed order #{order.id}"
                )
                if repair:
                    self.orders.remove(order)
        if self._active_order is not None and self._active_order not in self.orders:
            issues.append(f"rider #{self.rider_id} active order is not in its queue")
            if repair:
                self._active_order = None
                self._waypoints = []
        if self._active_order is None and self.state != STATE_IDLE:
            issues.append(f"rider #{self.rider_id} not idle without an active order")
            if repair:
                self.state = STATE_IDLE
        return issues

    def to_dict(self):
        """Serialise the rider to a JSON-compatible dictionary.

        Returns:
            Dictionary describing the rider.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "distance_traveled": self.distance_traveled,
        }

    def __repr__(self):
        return (
            f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
            f"state={self.state_name}, orders={len(self.orders)})"
        )

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": globalvar.get_value("tick", 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        LOGGER.debug("Rider %s: %s order=%s", self.rider_id, event, order_id)

    def _occupied_points(self):
        """Return positions of all other riders, used for conflict avoidance."""
        riders = globalvar.get_value("riders", []) or []
        return {rider.position for rider in riders if rider is not self}

    def _accept(self, order):
        """Accept the head order: plan its route and enter picking-up state."""
        self._waypoints = self.plan_route_for(order)
        self._active_order = order
        self.state = STATE_PICKING_UP
        self.special_case = (
            self.x == order.res_pos[0] or self.y == order.res_pos[1]
        )
        order.set_status(order_model.STATUS_PICKING_UP)
        self._record(EVENT_ACCEPTED, order.id)

    def _advance(self):
        """Move along the planned waypoints using up to ``speed`` units."""
        budget = self.speed
        while self._waypoints and budget > 0:
            target_x, target_y, event = self._waypoints[0]

            dx = target_x - self.x
            if dx:
                step = min(abs(dx), budget)
                self.x += step if dx > 0 else -step
                budget -= step
                self.distance_traveled += step

            dy = target_y - self.y
            if dy and budget > 0:
                step = min(abs(dy), budget)
                self.y += step if dy > 0 else -step
                budget -= step
                self.distance_traveled += step

            if self.x == target_x and self.y == target_y:
                self._waypoints.pop(0)
                if event is not None:
                    self._on_arrival(event)

    def _on_arrival(self, event):
        """Handle reaching a destination (restaurant or customer)."""
        order = self._active_order
        if order is None:
            return

        if event == EVENT_ARRIVED:
            self.state = STATE_DELIVERING
            order.set_status(order_model.STATUS_DELIVERING)
            self._record(EVENT_ARRIVED, order.id)
        elif event == EVENT_DELIVERED:
            tick = globalvar.get_value("tick", 0)
            order.complete(tick)
            if order in self.orders:
                self.orders.remove(order)
            self._active_order = None
            self._waypoints = []
            self.state = STATE_IDLE
            self.special_case = False
            self._record(EVENT_DELIVERED, order.id)
            self._settle_funds(order)

    def _settle_funds(self, order):
        """Credit the delivery fee and deduct any lateness penalty."""
        fee = config.get_param("order_fee")
        late_ticks = max(0, (order.time_taken or 0) - config.get_param("on_time_ticks"))
        penalty = config.get_param("late_penalty") * late_ticks
        funds = globalvar.get_value("funds", 0)
        globalvar.set_value("funds", funds + fee - penalty)
        LOGGER.info(
            "Order %s settled: fee=%s penalty=%s", order.id, fee, penalty
        )
