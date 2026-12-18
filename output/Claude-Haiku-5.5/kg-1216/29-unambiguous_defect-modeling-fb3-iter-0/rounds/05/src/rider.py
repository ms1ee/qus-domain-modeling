"""Rider model: state machine, movement along streets, and event logging."""

import logging

import globalvar
from config import get_setting
from grid import random_street_point
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

_planner = PathPlanner()


def _current_tick():
    """Return the current simulation tick from the global store."""
    return int(globalvar.get_value("current_tick", 0))


class Rider:
    """A delivery rider who moves along streets and serves orders.

    Attributes:
        rider_id: Unique positive integer identifier.
        x: Current horizontal position.
        y: Current vertical position.
        speed: Distance covered per tick.
        state: ``IDLE`` (0), ``PICKING_UP`` (1) or ``DELIVERING`` (2).
        orders: Assigned orders; the first element is the active order.
        special_case: True while the rider is in the same column as its
            current target but not yet there (directly above or below).
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id):
        """Create a rider on a street point (not a restaurant/customer spot).

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = random_street_point()
        self.speed = int(get_setting("rider_speed"))
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._path = []
        self._path_target = None
        self._record(EVENT_SPAWN, None)

    @property
    def position(self):
        """Return the current position as a tuple ``(x, y)``."""
        return (self.x, self.y)

    def current_target(self):
        """Return the destination of the active order for the current state.

        Returns:
            Restaurant position while picking up, customer position while
            delivering, or ``None`` when the rider has no orders.
        """
        if not self.orders:
            return None
        order = self.orders[0]
        return order.res_pos if self.state == PICKING_UP else order.cus_pos

    def move(self):
        """Advance the rider by one tick.

        Handles idle-to-picking-up transitions when an order is queued,
        moves along the planned route, and processes arrival at the
        restaurant and at the customer.
        """
        if not self.orders:
            self.state = IDLE
            self._reset_path()
            self.special_case = False
            return

        if self.state == IDLE:
            self.state = PICKING_UP
            self._record(EVENT_ACCEPTED, self.orders[0].id)

        order = self.orders[0]
        target = self.current_target()
        if self._at(target):
            self._handle_arrival(order)
            return

        self._travel(target)
        if self._at(target):
            self._handle_arrival(order)

    def recover(self):
        """Reset transient movement data after an unexpected error."""
        self._reset_path()
        self.special_case = False
        if not self.orders:
            self.state = IDLE

    def to_dict(self):
        """Serialise the rider to a JSON-compatible dictionary.

        Returns:
            Dictionary describing the rider and its event log.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES[self.state],
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": list(self.log),
        }

    def _at(self, target):
        """Return True if the rider stands on ``target``."""
        return target is not None and (self.x, self.y) == tuple(target)

    def _travel(self, target):
        """Advance along the planned route by at most ``speed`` units.

        Args:
            target: Destination position for the current leg.
        """
        if self._path_target != target or not self._path:
            planned = _planner.plan((self.x, self.y), target)
            if planned is None:
                logger.warning("Rider %d cannot reach %s", self.rider_id, target)
                planned = []
            self._path = planned
            self._path_target = target

        budget = self.speed
        while budget > 0 and self._path:
            next_point = self._path[0]
            dx = next_point[0] - self.x
            dy = next_point[1] - self.y
            distance = abs(dx) + abs(dy)
            if distance <= budget:
                self.x, self.y = next_point
                self._path.pop(0)
                budget -= distance
            else:
                if dx:
                    self.x += budget if dx > 0 else -budget
                else:
                    self.y += budget if dy > 0 else -budget
                budget = 0

        self.special_case = self.x == target[0] and not self._at(target)

    def _handle_arrival(self, order):
        """Process reaching the current target.

        Args:
            order: The active order at the head of ``orders``.
        """
        tick = _current_tick()
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.mark_picked_up(tick)
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
        elif self.state == DELIVERING:
            order.complete(tick)
            self._record(EVENT_DELIVERED, order.id)
            self.orders.pop(0)
            if self.orders:
                self.state = PICKING_UP
                self._record(EVENT_ACCEPTED, self.orders[0].id)
            else:
                self.state = IDLE
        self._reset_path()
        self.special_case = False

    def _reset_path(self):
        """Discard any cached route."""
        self._path = []
        self._path_target = None

    def _record(self, event, order_id):
        """Append an event entry to the rider log.

        Args:
            event: Event name (one of the ``EVENT_*`` constants).
            order_id: Related order identifier, or ``None``.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider %d %s order=%s at (%d,%d)", self.rider_id, event, order_id, self.x, self.y)
