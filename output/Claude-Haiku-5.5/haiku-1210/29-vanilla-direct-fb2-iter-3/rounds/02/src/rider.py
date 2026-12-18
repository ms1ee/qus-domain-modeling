"""Rider model: state machine, movement along streets and event log.

State machine:
    IDLE (0)        -> PICKING_UP (1)  when an order is queued on the rider
    PICKING_UP (1)  -> DELIVERING (2)  on arrival at the restaurant
    DELIVERING (2)  -> IDLE (0)        on arrival at the customer
"""

import collections
import logging

import globalvar
from path_planner import PathPlanner

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

MAX_WAIT_TICKS = 3

logger = logging.getLogger("dispatch.rider")
_planner = PathPlanner()


class Rider:
    """A delivery rider that moves on the street grid and serves orders."""

    def __init__(self, rider_id, x=None, y=None, speed=None):
        """Create a rider and log its spawn event.

        Args:
            rider_id: Unique integer identifier.
            x: Optional initial x coordinate (defaults to system parameter).
            y: Optional initial y coordinate (defaults to system parameter).
            speed: Optional speed in units per tick (defaults to parameter).
        """
        params = globalvar.get_value("params") or globalvar.DEFAULT_PARAMS
        self.rider_id = rider_id
        self.x = int(params["initial_x"] if x is None else x)
        self.y = int(params["initial_y"] if y is None else y)
        self.speed = int(params["rider_speed"] if speed is None else speed)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self.path = collections.deque()
        self.wait_ticks = 0
        self.distance_travelled = 0
        self._record(EVENT_SPAWN, None)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    def position(self):
        """Return the current position as an (x, y) tuple."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
        }

    # ------------------------------------------------------------------
    # Behaviour
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick.

        The rider spends up to ``speed`` units of movement per tick. State
        transitions on arrival happen immediately and any remaining movement
        budget is spent on the next leg of the journey in the same tick.
        """
        budget = self.speed
        while True:
            if self.state == IDLE:
                if not self.orders:
                    return
                self._start_pickup()

            if not self.orders:
                self.recover()
                return

            order = self.orders[0]
            target = self._target_for(order)

            if not self.path:
                if self.position() == target:
                    self._on_arrival(order)
                    continue
                self.path = collections.deque(
                    _planner.plan(self.position(), target))
                if not self.path:
                    self._on_arrival(order)
                    continue

            if budget <= 0:
                return

            next_point = self.path[0]
            if self._blocked_at(next_point) and self.wait_ticks < MAX_WAIT_TICKS:
                # Yield to an active rider occupying the next street point.
                self.wait_ticks += 1
                self.special_case = True
                return

            self.path.popleft()
            self.x, self.y = next_point
            self.distance_travelled += 1
            budget -= 1
            self.wait_ticks = 0
            self.special_case = False

            if self.position() == target:
                self._on_arrival(order)

    def recover(self):
        """Restore a consistent state after an error or inconsistency."""
        self.path.clear()
        self.wait_ticks = 0
        self.special_case = False
        if not self.orders:
            self.state = IDLE

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------
    def _target_for(self, order):
        """Return the current destination for the given order."""
        if self.state == PICKING_UP:
            return order.res_pos
        return order.cus_pos

    def _start_pickup(self):
        """Transition IDLE -> PICKING_UP for the first queued order."""
        order = self.orders[0]
        self.state = PICKING_UP
        self.path.clear()
        order.mark_picking_up()
        self._record(EVENT_ACCEPTED, order.id)

    def _on_arrival(self, order):
        """Handle arrival at the current target and transition state."""
        tick = globalvar.get_value("tick", 0)
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.mark_delivering(tick)
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
        elif self.state == DELIVERING:
            if order in self.orders:
                self.orders.remove(order)
            order.complete(tick)
            self._record(EVENT_DELIVERED, order.id)
            self.recover()
        self.path.clear()

    def _blocked_at(self, point):
        """Return True if another rider with active orders occupies ``point``.

        Idle riders with no assigned orders are parked and never block
        movement, so a rider is only held back by riders that are actively
        serving an order.
        """
        for other in globalvar.get_value("riders", []) or []:
            if other is self or not other.orders:
                continue
            if (other.x, other.y) == point:
                return True
        return False

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log.

        Args:
            event: One of the EVENT_* constants.
            order_id: Related order id, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": globalvar.get_value("tick", 0),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider #%s %s order=%s at (%s,%s)",
                    self.rider_id, event, order_id, self.x, self.y)
