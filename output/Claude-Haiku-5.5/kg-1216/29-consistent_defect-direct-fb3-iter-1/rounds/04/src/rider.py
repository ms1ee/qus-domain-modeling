"""Rider model: state machine, movement along streets and delivery log."""

import logging
import math

from globalvar import get_value
from path_planner import GridPoint, PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

# Initial rider speed (units/tick) as specified for newly recruited riders.
RIDER_SPEED = 10
# Spawn at the centre of grid cell (4, 4) per the grid-centre rule
# center = (grid // 100) * 100 + 50.
SPAWN_POSITION = (450, 450)
DEADLOCK_WAIT_TICKS = 2

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Attributes:
        rider_id (int): Unique identifier.
        x, y (int): Current coordinates.
        speed (int): Movement in units per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Assigned orders, including completed history.
        special_case (bool): True while the rider is waiting or rerouting.
        log (list[dict]): Status change records with keys ``event``,
            ``order_id``, ``time``, ``x``, ``y``, ``state`` and ``rider_id``.
    """

    def __init__(self, rider_id):
        """Create a rider at the spawn position in the idle state.

        Args:
            rider_id: Unique rider identifier.
        """
        self.rider_id = rider_id
        self.x, self.y = SPAWN_POSITION
        self.speed = RIDER_SPEED
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.wait_ticks = 0
        self.log = []
        self._log("spawn", None)

    # ------------------------------------------------------------------ #
    # Queries
    # ------------------------------------------------------------------ #
    @property
    def position(self):
        """Return the current ``(x, y)`` position as a GridPoint."""
        return GridPoint(self.x, self.y)

    @property
    def location(self):
        """Return the current ``(x, y)`` location (alias of ``position``)."""
        return GridPoint(self.x, self.y)

    @property
    def pos(self):
        """Return the current ``(x, y)`` position (alias of ``position``)."""
        return GridPoint(self.x, self.y)

    @property
    def coords(self):
        """Return the current ``(x, y)`` position (alias of ``position``)."""
        return GridPoint(self.x, self.y)

    @property
    def coordinates(self):
        """Return the current ``(x, y)`` position (alias of ``position``)."""
        return GridPoint(self.x, self.y)

    def current_order(self):
        """Return the first order that is not completed, or None."""
        for order in self.orders:
            if order.status != "completed":
                return order
        return None

    def active_orders(self):
        """Return the list of orders that are not yet completed."""
        return [order for order in self.orders if order.status != "completed"]

    def is_idle(self):
        """Return True when the rider has no active work."""
        return self.state == IDLE and not self.active_orders()

    def distance_to(self, point):
        """Return the Euclidean distance from the rider to ``point``.

        Args:
            point: ``(x, y)`` tuple.

        Returns:
            Euclidean distance as a float.
        """
        return math.hypot(self.x - point[0], self.y - point[1])

    # ------------------------------------------------------------------ #
    # Movement and state machine
    # ------------------------------------------------------------------ #
    def move(self, occupied=None):
        """Advance the rider by one tick.

        Performs up to ``speed`` unit steps along streets, handles arrival at
        the restaurant (picking up -> delivering) and at the customer
        (delivering -> picking up or idle), and avoids occupied cells.

        Args:
            occupied: Iterable of ``(x, y)`` positions held by other riders.

        Returns:
            List of log entries generated during this tick.
        """
        start_index = len(self.log)
        blocked = set(occupied) if occupied else set()

        if self.current_order() is None:
            self._reset_to_idle()
            return self.log[start_index:]

        self._process_arrivals()
        budget = self.speed
        while budget > 0:
            order = self.current_order()
            if order is None or self.state == IDLE:
                break
            goal = self._target(order)
            if not self._step_towards(goal, blocked):
                break
            budget -= 1
            self._process_arrivals()
        return self.log[start_index:]

    def _target(self, order):
        """Return the current destination for ``order``."""
        if self.state == PICKING_UP:
            return order.restaurant
        return order.customer

    def _step_towards(self, goal, blocked):
        """Take one unit step toward ``goal`` if the cell is free.

        Returns:
            True if the rider moved, False if it waited.
        """
        current = (self.x, self.y)
        candidate = _PLANNER.next_step(current, goal)
        if candidate in blocked:
            self.wait_ticks += 1
            self.special_case = True
            if self.wait_ticks < DEADLOCK_WAIT_TICKS:
                return False
            alternative = _PLANNER.next_step(current, goal, avoid_deadlock=True)
            if alternative == current or alternative in blocked:
                return False
            candidate = alternative
        self.wait_ticks = 0
        self.special_case = False
        self.x, self.y = candidate
        return True

    def _process_arrivals(self):
        """Apply all state transitions triggered by the current position."""
        while True:
            order = self.current_order()
            if order is None:
                self._reset_to_idle()
                return

            position = (self.x, self.y)
            if self.state == IDLE:
                self._start_order(order)
                continue

            if self.state == PICKING_UP and position == tuple(order.restaurant):
                self.state = DELIVERING
                order.status = "delivering"
                self._log("arrived_at_merchant", order.id)
                continue

            if self.state == DELIVERING and position == tuple(order.customer):
                order.mark_completed(get_value("tick", 0))
                self._log("delivered_to_customer", order.id)
                next_order = self.current_order()
                if next_order is None:
                    self._reset_to_idle()
                    return
                self._start_order(next_order)
                continue
            return

    def _start_order(self, order):
        """Transition from idle (or after a delivery) to picking up."""
        self.state = PICKING_UP
        self.special_case = False
        self.wait_ticks = 0
        order.status = "picking_up"
        self._log("accepted_order", order.id)

    def _reset_to_idle(self):
        """Return the rider to the idle state without logging an event."""
        self.state = IDLE
        self.special_case = False
        self.wait_ticks = 0

    # ------------------------------------------------------------------ #
    # Logging and serialisation
    # ------------------------------------------------------------------ #
    def _log(self, event, order_id):
        """Append a status change record to the rider log.

        Args:
            event: One of "spawn", "accepted_order", "arrived_at_merchant",
                "delivered_to_customer".
            order_id: Related order ID or None.

        Returns:
            The created log entry.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": get_value("tick", 0),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider %s event=%s order=%s", self.rider_id, event, order_id)
        return entry

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": list(self.log),
        }
