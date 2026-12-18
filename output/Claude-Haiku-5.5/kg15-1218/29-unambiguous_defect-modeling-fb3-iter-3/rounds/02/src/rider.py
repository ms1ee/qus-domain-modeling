"""Rider model: state machine, movement and event log.

Rider state transitions:
    Idle (0) -> Picking Up (1) when an order is accepted,
    Picking Up (1) -> Delivering (2) on arrival at the restaurant,
    Delivering (2) -> Idle (0) on delivery to the customer.
"""

import logging
import random

import globalvar
from grid_map import CELL_SIZE, GRID_DIMENSION
from path_planner import PathPlanner

logger = logging.getLogger("fooddispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "Idle",
    STATE_PICKING_UP: "Picking Up",
    STATE_DELIVERING: "Delivering",
}
MAX_WAIT_TICKS = 3
DEFAULT_MIN_SPEED = 10
DEFAULT_MAX_SPEED = 10

_planner = PathPlanner()


def _current_tick():
    """Return the current simulated tick, defaulting to 0."""
    tick = globalvar.get_value("tick")
    return tick if tick is not None else 0


def _random_road_point():
    """Return a random interior point on a street that is not an intersection.

    The point is the middle of a block: exactly one of its coordinates is a
    multiple of 100 (it lies on a street) and the other is a cell centre, so
    it is never a restaurant/customer intersection. Streets on the outer
    border of the map are avoided.

    Returns:
        Tuple ``(x, y)`` of integer coordinates within the map.
    """
    half = CELL_SIZE // 2
    if random.random() < 0.5:
        # Horizontal interior street, mid-block along x.
        gx = random.randint(0, GRID_DIMENSION - 1)
        gy = random.randint(1, GRID_DIMENSION - 1)
        return gx * CELL_SIZE + half, gy * CELL_SIZE
    # Vertical interior street, mid-block along y.
    gx = random.randint(1, GRID_DIMENSION - 1)
    gy = random.randint(0, GRID_DIMENSION - 1)
    return gx * CELL_SIZE, gy * CELL_SIZE + half


class Rider:
    """A delivery rider that moves along streets and serves orders."""

    def __init__(self, rider_id, min_speed=DEFAULT_MIN_SPEED,
                 max_speed=DEFAULT_MAX_SPEED):
        """Create a rider on a random interior street point.

        Args:
            rider_id: Unique integer identifier.
            min_speed: Lower bound for the speed (units per tick).
            max_speed: Upper bound for the speed (units per tick).

        Raises:
            ValueError: If the speed bounds are invalid.
        """
        if min_speed <= 0 or max_speed < min_speed:
            raise ValueError("Invalid rider speed range.")
        self.rider_id = rider_id
        self.x, self.y = _random_road_point()
        self.speed = random.randint(min_speed, max_speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.log = []
        self._wait_ticks = 0
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current position as a tuple ``(x, y)``."""
        return (self.x, self.y)

    def _record(self, event, order_id):
        """Append a status-change entry to the rider's log.

        Args:
            event: Event name such as ``"accepted_order"``.
            order_id: Related order identifier, or None.
        """
        self.log.append({
            "tick": _current_tick(),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        logger.debug("rider %d %s order=%s", self.rider_id, event, order_id)

    def move(self):
        """Advance the rider by one tick.

        Starts a pickup if an order is waiting, moves up to ``speed`` units
        along the planned route, and performs any state transitions reached.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning("rider %d inconsistent state, recovering",
                               self.rider_id)
                self.recover()
            return
        if self.state == STATE_IDLE:
            self._begin_pickup()
        self._advance(self.speed)
        self._advance_stages()

    def _begin_pickup(self):
        """Accept the first queued order and head to its restaurant."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self.path = _planner.plan(self.position, order.res_pos)
        self._record("accepted_order", order.id)

    def _advance(self, budget):
        """Move along the current path using at most ``budget`` units.

        A rider that would step onto a point occupied by another active rider
        waits. After ``MAX_WAIT_TICKS`` waits it proceeds to avoid deadlock.

        Args:
            budget: Maximum number of units to travel this tick.
        """
        while budget > 0 and self.path:
            nx, ny = self.path[0]
            dx = nx - self.x
            dy = ny - self.y
            distance = abs(dx) + abs(dy)
            if distance <= budget:
                if self._is_occupied(nx, ny):
                    if self._wait_ticks < MAX_WAIT_TICKS:
                        self._wait_ticks += 1
                        self.special_case = True
                        return
                    logger.warning("rider %d breaks deadlock at (%d,%d)",
                                   self.rider_id, nx, ny)
                self.x, self.y = nx, ny
                self.path.pop(0)
                budget -= distance
                self._wait_ticks = 0
                self.special_case = False
            else:
                if dx != 0:
                    self.x += budget if dx > 0 else -budget
                else:
                    self.y += budget if dy > 0 else -budget
                budget = 0

    def _is_occupied(self, x, y):
        """Return True if another active rider stands at ``(x, y)``.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            Boolean result.
        """
        for other in globalvar.get_value("riders") or []:
            if other is self or other.state == STATE_IDLE:
                continue
            if other.x == x and other.y == y:
                return True
        return False

    def _advance_stages(self):
        """Perform state transitions once the current route is finished."""
        while self.orders and not self.path:
            order = self.orders[0]
            if self.state == STATE_PICKING_UP:
                self.state = STATE_DELIVERING
                order.status = "delivering"
                self._record("arrived_at_merchant", order.id)
                self.path = _planner.plan(self.position, order.cus_pos)
            elif self.state == STATE_DELIVERING:
                self._complete_order()
                return
            else:
                return

    def _complete_order(self):
        """Finish the current order and release the rider."""
        order = self.orders.pop(0)
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False
        self._wait_ticks = 0
        order.complete(_current_tick())
        self._record("delivered_to_customer", order.id)

    def recover(self):
        """Reset motion state after an inconsistency or error."""
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False
        self._wait_ticks = 0

    def to_dict(self):
        """Serialise the rider to a JSON-compatible dictionary.

        Returns:
            Dictionary with rider attributes and its event log.
        """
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
