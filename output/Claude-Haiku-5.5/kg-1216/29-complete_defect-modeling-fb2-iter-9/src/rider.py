"""Rider entity: state machine, route following and event logging.

Rider states:
    0 = idle (available for new orders)
    1 = picking up (en route to the restaurant)
    2 = delivering (en route to the customer)

State transitions:
    idle -> picking up   when an unstarted order is present in ``orders``
    picking up -> delivering   on arrival at the restaurant
    delivering -> idle   on delivery to the customer
"""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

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

# Order statuses that mean the order has been handed to a rider but the
# rider has not yet started on it. Orders created directly and appended to
# ``rider.orders`` are treated the same as orders marked by ``assign_to``.
UNSTARTED_STATUSES = ("created", "assigned")


class Rider:
    """A delivery rider that moves on the grid and serves orders."""

    def __init__(self, rider_id):
        """Create an idle rider at the configured spawn location.

        Args:
            rider_id: Unique integer identifier.
        """
        cfg = globalvar.get_value("config")
        self.rider_id = int(rider_id)
        self.x = int(cfg["spawn_x"])
        self.y = int(cfg["spawn_y"])
        self.speed = int(cfg["rider_speed"])
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.current_order = None
        self.total_distance = 0
        self.log = []
        self._planner = PathPlanner()
        self._record(EVENT_SPAWN, None)
        logger.info("Rider #%d spawned at (%d, %d)", self.rider_id, self.x, self.y)

    def __repr__(self):
        return (
            f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
            f"state={self.state_name})"
        )

    @property
    def state_name(self):
        """Human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self):
        """Advance this rider by one tick.

        Starts newly assigned orders, moves along the planned route by up to
        ``speed`` units, and performs pickup and delivery transitions when the
        rider reaches a destination.
        """
        tick = self._tick()
        if self.state == STATE_IDLE:
            order = self._next_unstarted_order()
            if order is None:
                return
            self._accept_order(order, tick)

        budget = self.speed
        while budget > 0 and self.current_order is not None:
            if not self.route:
                if self.state == STATE_PICKING_UP:
                    self._arrive_at_merchant()
                    continue
                if self.state == STATE_DELIVERING:
                    self._deliver_to_customer(tick)
                break
            budget -= self._step(budget)

    def _tick(self):
        """Return the current simulated time."""
        return int(globalvar.get_value("tick", 0))

    def _record(self, event, order_id):
        """Append a status change entry to the rider's log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": self._tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _next_unstarted_order(self):
        """Return the first assigned order that has not been started yet."""
        for order in self.orders:
            if order.status in UNSTARTED_STATUSES:
                return order
        return None

    def _occupied_points(self):
        """Return positions currently held by the other riders."""
        riders = globalvar.get_value("riders", []) or []
        return {(r.x, r.y) for r in riders if r is not self}

    def _plan(self, target):
        """Compute a route to ``target`` avoiding other riders' positions."""
        tx, ty = target
        self.special_case = self.x == tx
        self.route = self._planner.plan_route(
            (self.x, self.y), (tx, ty), self._occupied_points()
        )
        logger.debug("Rider #%d planned route %s", self.rider_id, self.route)

    def _step(self, budget):
        """Move along the first waypoint of the route using at most ``budget``.

        Returns:
            Number of units moved this call (0 when only a waypoint was
            popped because the rider already stood on it).
        """
        if not self.route:
            return 0
        tx, ty = self.route[0]
        dx = tx - self.x
        dy = ty - self.y
        distance = abs(dx) + abs(dy)
        if distance == 0:
            self.route.pop(0)
            return 0
        step = min(budget, distance)
        if dx != 0:
            self.x += step if dx > 0 else -step
        else:
            self.y += step if dy > 0 else -step
        if step == distance:
            self.route.pop(0)
        self.total_distance += step
        if self.current_order is not None:
            self.current_order.distance += step
        return step

    def _accept_order(self, order, tick):
        """Transition idle -> picking up for the given order."""
        self.state = STATE_PICKING_UP
        self.current_order = order
        if order.rider_id is None:
            order.rider_id = self.rider_id
        if order not in self.orders:
            self.orders.append(order)
        order.status = "picking_up"
        self._record(EVENT_ACCEPTED, order.id)
        logger.info("Rider #%d accepted order #%d at tick %d", self.rider_id, order.id, tick)
        self._plan(order.restaurant_cell)

    def _arrive_at_merchant(self):
        """Transition picking up -> delivering on arrival at the restaurant."""
        order = self.current_order
        self._record(EVENT_ARRIVED, order.id)
        self.state = STATE_DELIVERING
        order.status = "delivering"
        logger.info("Rider #%d arrived at restaurant for order #%d", self.rider_id, order.id)
        self._plan(order.customer_cell)

    def _deliver_to_customer(self, tick):
        """Transition delivering -> idle and settle the order's accounts."""
        order = self.current_order
        self._record(EVENT_DELIVERED, order.id)
        order.complete(tick)
        if order in self.orders:
            self.orders.remove(order)
        self.current_order = None
        self.state = STATE_IDLE
        self.route = []
        self.special_case = False
        cfg = globalvar.get_value("config")
        funds = int(globalvar.get_value("funds", 0))
        globalvar.set_value("funds", funds + int(cfg["order_fee"]) - int(cfg["rider_pay"]))
        logger.info("Rider #%d delivered order #%d at tick %d", self.rider_id, order.id, tick)
