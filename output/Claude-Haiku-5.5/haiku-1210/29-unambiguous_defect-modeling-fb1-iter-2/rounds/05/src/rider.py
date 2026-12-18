"""Rider model: state machine, movement and order execution.

State transitions (at most one per tick):
    IDLE (0)       -> PICKING_UP (1)  when an order is accepted
    PICKING_UP (1) -> DELIVERING (2)  when the restaurant is reached
    DELIVERING (2) -> IDLE (0)        when the customer is reached and no
                                       further orders are queued

Snake_case attributes are primary; camelCase aliases (``riderId``,
``specialCase``) are provided for compatibility with the domain model.
"""

import logging
import random

import globalvar
from geo import CELL_SIZE, MAP_SIZE
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}

MIN_SPEED = 60
MAX_SPEED = 100
MAX_LOG_ENTRIES = 2000


def _current_tick():
    """Return the simulated tick stored in the global variables."""
    return globalvar.get_value("current_tick", 0)


def _random_road_point():
    """Return a random integer point located on a street."""
    intersections = MAP_SIZE // CELL_SIZE
    if random.random() < 0.5:
        return random.randint(0, intersections) * CELL_SIZE, random.randint(0, MAP_SIZE)
    return random.randint(0, MAP_SIZE), random.randint(0, intersections) * CELL_SIZE


class Rider:
    """A delivery rider that moves on the street grid and executes orders."""

    def __init__(self, rider_id):
        """Create an idle rider on a random road point.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = rider_id
        self.x, self.y = _random_road_point()
        self.speed = random.randint(MIN_SPEED, MAX_SPEED)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._log("spawn", None)

    # ----- camelCase aliases ------------------------------------------
    @property
    def riderId(self):
        """Alias of :attr:`rider_id`."""
        return self.rider_id

    @riderId.setter
    def riderId(self, value):
        self.rider_id = value

    @property
    def specialCase(self):
        """Alias of :attr:`special_case`."""
        return self.special_case

    @specialCase.setter
    def specialCase(self, value):
        self.special_case = bool(value)

    @property
    def position(self):
        """Current ``[x, y]`` position as a list."""
        return [self.x, self.y]

    @property
    def state_name(self):
        """Human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _at(self, point):
        """Return True if the rider stands exactly on ``point``."""
        return self.x == point[0] and self.y == point[1]

    def move(self):
        """Advance the rider by one tick.

        Each tick performs at most one state transition. An idle rider with a
        queued order accepts it (no movement that tick). A busy rider spends up
        to ``speed`` unit steps towards its current target; if it reaches the
        target, the state changes and the movement for that tick ends.

        Returns:
            List of :class:`order_model.Order` objects completed during this tick.
        """
        tick = _current_tick()
        completed = []

        if self.state == IDLE:
            if self.orders:
                self._accept_next_order(tick)
            return completed

        if not self.orders:
            self.state = IDLE
            self.special_case = False
            return completed

        order = self.orders[0]
        target = order.res_pos if self.state == PICKING_UP else order.cus_pos
        self._travel(target, self.speed)
        if not self._at(target):
            # Budget exhausted or blocked by a higher-priority rider.
            return completed

        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.status = "delivering"
            self._log("arrived_at_merchant", order.id, tick)
        else:
            order.complete(tick)
            self.orders.pop(0)
            self._log("delivered_to_customer", order.id, tick)
            completed.append(order)
            if not self.orders:
                self.state = IDLE
                self.special_case = False
        return completed

    def _accept_next_order(self, tick):
        """Start picking up the first order in the queue."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.status = "picking_up"
        self._log("accepted_order", order.id, tick)

    def _travel(self, target, budget):
        """Move towards ``target`` using the path planner.

        Returns:
            The remaining step budget.
        """
        tx, ty = target[0], target[1]
        x, y, remaining, _blocked = PathPlanner.advance(
            self.x, self.y, tx, ty, budget, self._is_occupied
        )
        self.x, self.y = x, y
        self.special_case = PathPlanner.is_aligned(x, y, tx, ty)
        return remaining

    def _is_occupied(self, nx, ny):
        """Conflict avoidance check for the cell ``(nx, ny)``.

        A cell is blocked when a busy rider with a *lower* ID stands on it.
        Because only lower-ID riders can block, the wait-for relation is
        strictly ordered by ID, so deadlocks cannot form.
        """
        for other in globalvar.get_value("riders", []) or []:
            if other is self:
                continue
            if (
                other.rider_id < self.rider_id
                and other.state != IDLE
                and other.x == nx
                and other.y == ny
            ):
                return True
        return False

    def _log(self, event, order_id, tick=None):
        """Append a status-change record to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick() if tick is None else tick,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[: len(self.log) - MAX_LOG_ENTRIES]
        logger.debug("rider %s: %s (order %s)", self.rider_id, event, order_id)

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
        }
