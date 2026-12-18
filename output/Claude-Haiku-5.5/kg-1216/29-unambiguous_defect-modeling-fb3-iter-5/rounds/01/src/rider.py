"""Rider entity: state machine, movement along streets, and event logging.

State machine:
    IDLE (0) --order assigned--> PICKING_UP (1) --reached restaurant--> DELIVERING (2)
    DELIVERING (2) --delivered--> IDLE (0), or PICKING_UP (1) if more orders queued.

Riders start on a street (possibly mid-block) and follow street-constrained
waypoint paths produced by ``PathPlanner.route``.  Orders are served first-in
first-out from ``rider.orders``.  Riders are not blocked by one another, so
they share streets without deadlock.
"""

import logging

import globalvar
from constants import DEFAULT_RIDER_SPEED, DELIVERY_FEE
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id (int): Unique identifier.
        x, y (int): Current coordinates.
        speed (int): Units travelled per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Assigned orders, head is the active order.
        special_case (bool): True when the rider is directly above/below or
            left/right of its current target.
        distance_travelled (float): Total distance moved.
        completed_count (int): Number of completed deliveries.
        log (list[dict]): Status-change records with keys ``event`` and
            ``order_id`` (plus time, position and state).
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2

    def __init__(self, rider_id, start=None, speed=None):
        """Create a rider.

        Args:
            rider_id: Unique integer identifier.
            start: Optional ``(x, y)`` road starting point.  When omitted, a
                street point far from existing riders is chosen.
            speed: Optional speed in units per tick.
        """
        self.rider_id = int(rider_id)
        self._planner = PathPlanner()
        if start is None:
            start = self._choose_start()
        self.x, self.y = int(start[0]), int(start[1])
        if speed is None:
            speed = globalvar.get_value("rider_speed", DEFAULT_RIDER_SPEED)
        self.speed = max(1, int(speed))
        self.state = self.IDLE
        self.orders = []
        self.special_case = False
        self.distance_travelled = 0.0
        self.completed_count = 0
        self.log = []
        self._path = []
        self._path_target = None
        self._record("spawn", None)

    def __repr__(self):
        return f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), state={self.state})"

    @property
    def position(self):
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    def _choose_start(self):
        """Choose a road point (on a street, not a location) far from other riders."""
        candidates = PathPlanner.mid_block_points()
        existing = [r.position for r in globalvar.get_value("riders", []) if r is not self]
        if not existing:
            return (400, 450)
        return max(
            candidates,
            key=lambda p: (min(PathPlanner.distance(p, e) for e in existing), -p[0], -p[1]),
        )

    def _now(self):
        """Return the current simulated tick."""
        return int(globalvar.get_value("simulated_time", 0))

    def _record(self, event, order_id):
        """Append a status-change entry to ``self.log``."""
        self.log.append({
            "time": self._now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def move(self):
        """Advance the rider by one tick.

        Handles order acceptance (idle -> picking up), arrival at the restaurant
        (picking up -> delivering) and delivery completion (delivering -> idle).
        """
        if not self.orders:
            if self.state != self.IDLE:
                logger.warning("Rider %d in state %d without orders; resetting",
                               self.rider_id, self.state)
                self.state = self.IDLE
            self.special_case = False
            return

        order = self.orders[0]
        if self.state == self.IDLE:
            self.state = self.PICKING_UP
            self._record("accepted_order", order.id)

        if self.state == self.PICKING_UP:
            self._travel(order.restaurant_pos)
            if self.position == order.restaurant_pos:
                self.state = self.DELIVERING
                order.mark_picked_up()
                self._record("arrived_at_merchant", order.id)
        elif self.state == self.DELIVERING:
            self._travel(order.customer_pos)
            if self.position == order.customer_pos:
                self._complete_order(order)

    def _ensure_path(self, target):
        """Compute the street path to ``target`` when the target changes."""
        if self._path_target != target:
            self._path = self._planner.route(self.position, target)[1:]
            self._path_target = target

    def _travel(self, target):
        """Move up to ``speed`` units along the street path towards ``target``."""
        tx, ty = target
        self.special_case = self.x == tx or self.y == ty
        self._ensure_path(target)
        budget = self.speed
        while budget > 0 and self._path:
            wx, wy = self._path[0]
            if (self.x, self.y) == (wx, wy):
                self._path.pop(0)
                continue
            nx, ny, moved = self._planner.step_towards(self.x, self.y, wx, wy, budget)
            if moved == 0:
                break
            self.x, self.y = nx, ny
            budget -= moved
            self._add_distance(moved)

    def _add_distance(self, moved):
        """Accumulate travelled distance on the rider and its active order."""
        self.distance_travelled += moved
        if self.orders:
            self.orders[0].add_distance(moved)

    def _complete_order(self, order):
        """Finish the active order, release the rider and credit the fee."""
        self.orders.remove(order)
        order.complete(self._now())
        self.completed_count += 1
        fee = int(globalvar.get_value("delivery_fee", DELIVERY_FEE))
        globalvar.set_value("funds", int(globalvar.get_value("funds", 0)) + fee)
        self.special_case = False
        self._path = []
        self._path_target = None
        if self.orders:
            self.state = self.PICKING_UP
            self._record("delivered_to_customer", order.id)
            self._record("accepted_order", self.orders[0].id)
        else:
            self.state = self.IDLE
            self._record("delivered_to_customer", order.id)
