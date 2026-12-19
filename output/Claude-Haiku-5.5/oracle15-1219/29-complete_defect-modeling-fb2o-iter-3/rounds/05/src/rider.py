"""Rider model: grid movement, state transitions and activity logging."""

import logging

import globalvar
from order_model import STATUS_DELIVERING, STATUS_PICKING_UP
from path_planner import (EVENT_ARRIVED_MERCHANT, EVENT_DELIVERED,
                          PathPlanner)

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_SPEED = 10
SPAWN_X = 100
SPAWN_Y = 100

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"


class Rider:
    """A delivery rider that moves on the grid and carries orders.

    An order is assigned by appending it to ``rider.orders``. On the next
    ``move()`` call the rider plans a continuous route (pickup then
    delivery) for every newly appended order and begins to move.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current integer position.
        speed: Movement distance per tick in coordinate units.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: List of Order objects currently assigned.
        special_case: True while the rider is directly above or below
            its current target (straight-line movement).
        path: Remaining waypoints as ``(x, y, event, order)`` tuples.
        log: List of event dictionaries with keys including "event"
            and "order_id".
    """

    def __init__(self, rider_id, speed=DEFAULT_SPEED, x=SPAWN_X, y=SPAWN_Y):
        """Create a rider in the idle state.

        Args:
            rider_id: Unique integer identifier.
            speed: Positive integer movement speed (units per tick).
                Defaults to 10.
            x: Initial x coordinate (a street intersection). Defaults to 100.
            y: Initial y coordinate (a street intersection). Defaults to 100.

        Raises:
            ValueError: If speed is not a positive integer.
        """
        if isinstance(speed, bool) or not isinstance(speed, int) or speed <= 0:
            raise ValueError("speed must be a positive integer")
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = speed
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.log = []
        self._planned_ids = set()
        self._planner = PathPlanner()
        self._record(EVENT_SPAWN, None)

    def _record(self, event, order_id):
        """Append an entry to the rider activity log.

        Args:
            event: Event name.
            order_id: Related order identifier, or None.
        """
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": globalvar.get_value("tick", 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _update_state(self):
        """Derive the rider state from the assigned orders.

        Idle when no orders remain, picking up while any order has not
        been collected, and delivering once every order is collected.
        """
        if not self.orders:
            self.state = STATE_IDLE
        elif any(not order.picked_up for order in self.orders):
            self.state = STATE_PICKING_UP
        else:
            self.state = STATE_DELIVERING

    def _append_route(self, order):
        """Plan and append the route for one order to the path."""
        if self.path:
            start = (self.path[-1][0], self.path[-1][1])
        else:
            start = (self.x, self.y)
        points = self._planner.plan_order_route(
            start, order.res_pos, order.cus_pos, picked_up=order.picked_up)
        for x, y, event in points:
            self.path.append((x, y, event, order))

    def _sync_new_orders(self):
        """Plan routes for orders assigned since the last tick."""
        for order in self.orders:
            if order.id in self._planned_ids:
                continue
            self._append_route(order)
            self._planned_ids.add(order.id)
            if not order.picked_up:
                order.status = STATUS_PICKING_UP
            self._update_state()
            self._record(EVENT_ACCEPTED, order.id)

    def _reach_waypoints(self):
        """Consume waypoints at the current position and handle events.

        Returns:
            List of Order objects completed during this call.
        """
        completed = []
        while self.path and (self.x, self.y) == (self.path[0][0], self.path[0][1]):
            x, y, event, order = self.path.pop(0)
            if event == EVENT_ARRIVED_MERCHANT:
                order.picked_up = True
                order.status = STATUS_DELIVERING
                self._update_state()
                self._record(event, order.id)
            elif event == EVENT_DELIVERED:
                order.mark_completed(globalvar.get_value("tick", 0))
                if order in self.orders:
                    self.orders.remove(order)
                self._update_state()
                self._record(event, order.id)
                completed.append(order)
        return completed

    def _step(self):
        """Move ``speed`` units toward the next waypoint along one axis.

        Horizontal movement is performed first when the waypoint is not
        directly above or below. A straight vertical or horizontal move
        is the special case handled by ``special_case``.
        """
        tx, ty = self.path[0][0], self.path[0][1]
        if self.x != tx:
            step = min(self.speed, abs(tx - self.x))
            self.x += step if tx > self.x else -step
        elif self.y != ty:
            step = min(self.speed, abs(ty - self.y))
            self.y += step if ty > self.y else -step
        self.special_case = (self.x == tx and self.y != ty)

    def move(self):
        """Advance the rider by one tick.

        Plans routes for newly assigned orders, moves toward the next
        waypoint, and applies state transitions when waypoints are reached.

        Returns:
            List of Order objects delivered during this tick.
        """
        completed = []
        self._sync_new_orders()
        completed.extend(self._reach_waypoints())
        if self.path:
            self._step()
            completed.extend(self._reach_waypoints())
        return completed

    def recover(self):
        """Rebuild the route from the current orders after a fault."""
        logger.warning("Recovering route for rider %s", self.rider_id)
        self.path = []
        self.special_case = False
        for order in self.orders:
            self._append_route(order)
            self._planned_ids.add(order.id)
        self._update_state()

    def distance_to(self, x, y):
        """Return the Manhattan distance from the rider to ``(x, y)``."""
        return abs(self.x - x) + abs(self.y - y)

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
            "log": list(self.log),
        }
