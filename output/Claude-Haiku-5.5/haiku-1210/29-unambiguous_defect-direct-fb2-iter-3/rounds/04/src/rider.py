"""Rider model: state machine, street movement and order execution."""

import logging

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}


class Rider:
    """A delivery rider that executes assigned orders in queue order.

    Attributes:
        rider_id: Unique non-negative integer identifier.
        x, y: Current integer coordinates (always on a street once moving).
        speed: Units travelled per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True when the rider is aligned with its target or waiting.
        log: Chronological list of event dictionaries.
        distance_travelled: Total units moved since spawn.
        wait_ticks: Consecutive ticks spent yielding to another rider.
    """

    def __init__(self, rider_id):
        """Create a rider on a street with an initial speed and idle status.

        Args:
            rider_id: Non-negative integer identifier (the ID counter starts at 0).

        Raises:
            ValueError: If ``rider_id`` is not a non-negative integer.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) or rider_id < 0:
            raise ValueError("rider_id must be a non-negative integer")
        self.rider_id = rider_id
        self.x, self.y = PathPlanner.initial_road_position(rider_id)
        self.speed = (config.get_param("base_speed")
                      + config.get_param("speed_step") * (rider_id % 3))
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.distance_travelled = 0
        self.wait_ticks = 0
        self.log_event("spawn", None)

    @property
    def position(self):
        """Return the current position as a tuple (x, y)."""
        return (self.x, self.y)

    @property
    def current_order(self):
        """Return the active order, or None when the rider has no orders."""
        return self.orders[0] if self.orders else None

    @property
    def state_name(self):
        """Return a human readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def log_event(self, event, order_id):
        """Record a status-change entry in the rider's log.

        Args:
            event: One of "spawn", "accepted_order", "arrived_at_merchant",
                "delivered_to_customer".
            order_id: Related order id, or None.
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

    def move(self, occupied=None):
        """Advance the rider by one tick (one unit of simulated time).

        State transitions performed here:
            idle -> picking up  when an order is present (logs accepted_order)
            picking up -> delivering on reaching the restaurant
            delivering -> idle on reaching the customer

        Args:
            occupied: Optional set of positions held by other busy riders.
                The rider yields for up to ``max_wait_ticks`` ticks when its
                next position collides with one of them (conflict avoidance);
                the limit prevents deadlock.

        Returns:
            Units moved during this tick.
        """
        if not self.orders:
            self.state = IDLE
            self.special_case = False
            self.wait_ticks = 0
            return 0

        if self.state == IDLE:
            self._accept_order(self.orders[0])

        order = self.orders[0]
        target = order.res_pos if self.state == PICKING_UP else order.cus_pos
        new_pos, moved = PathPlanner.next_position(self.position, target, self.speed)

        if (occupied and new_pos != self.position and new_pos in occupied
                and self.wait_ticks < config.get_param("max_wait_ticks")):
            self.wait_ticks += 1
            self.special_case = True
            return 0
        self.wait_ticks = 0

        self.x, self.y = new_pos
        self.distance_travelled += moved
        order.distance += moved
        self.special_case = self.x == target[0] or self.y == target[1]

        if self.position == tuple(target):
            if self.state == PICKING_UP:
                self.state = DELIVERING
                order.status = "delivering"
                self.log_event("arrived_at_merchant", order.id)
            else:
                self._complete_order(order)
        return moved

    def _accept_order(self, order):
        """Transition from idle to picking up for the given order."""
        self.state = PICKING_UP
        order.status = "picking_up"
        self.log_event("accepted_order", order.id)

    def _complete_order(self, order):
        """Finish delivery, record efficiency data and release the rider."""
        tick = globalvar.get_value("tick", 0)
        order.status = "completed"
        order.complete_tick = tick
        order.time_taken = tick - (order.start_tick if order.start_tick is not None else tick)
        self.orders.remove(order)
        self.state = IDLE
        self.special_case = False
        self.log_event("delivered_to_customer", order.id)
        logger.info("Rider %d completed order %d", self.rider_id, order.id)

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "order_ids": [order.id for order in self.orders],
            "distance_travelled": self.distance_travelled,
            "special_case": self.special_case,
        }
