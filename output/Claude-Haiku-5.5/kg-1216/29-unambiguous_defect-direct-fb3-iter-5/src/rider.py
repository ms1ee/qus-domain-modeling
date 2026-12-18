"""Rider model: state machine, movement and order execution.

Rider states:
    0 (IDLE)        - available for new orders.
    1 (PICKING_UP)  - en route to the restaurant of the current order.
    2 (DELIVERING)  - en route to the customer of the current order.
"""

import logging

import globalvar
from config import DEFAULT_RIDER_SPEED, MAX_RIDERS, MAX_WAIT_TICKS, RIDER_COST, SPAWN_POINT
from path_planner import GridMap, PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

_GRID = GridMap()
_PLANNER = PathPlanner(_GRID)


def _now():
    """Return the current simulated tick."""
    return globalvar.get_value("tick", 0)


class Rider:
    """A delivery rider that moves along streets and executes orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current coordinates (integers, 0-800), always on a street.
        speed: Movement in units per tick.
        state: Current state enum (0 idle, 1 picking up, 2 delivering).
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while heading straight toward a target that is
            directly above/below/left/right of the rider.
        log: List of status-change entries (dicts with "event" and
            "order_id" keys plus tick and position details).
    """

    def __init__(self, rider_id):
        """Create a rider at the default road spawn point.

        Args:
            rider_id: Unique identifier assigned by the recruiting logic.
        """
        self.rider_id = rider_id
        self.x, self.y = SPAWN_POINT
        self.speed = DEFAULT_RIDER_SPEED
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._path = []
        self._wait_ticks = 0
        self._add_log("spawn")

    @property
    def position(self):
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def load(self):
        """Return the number of orders currently assigned to the rider."""
        return len(self.orders)

    def _add_log(self, event, order_id=None):
        """Append a status-change record to the rider log."""
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": _now(),
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )

    def _set_route(self, goal):
        """Plan a street route from the current position to ``goal``."""
        self._path = _PLANNER.plan(self.position, goal)
        self._wait_ticks = 0
        self.special_case = self.position != tuple(goal) and (
            self.x == goal[0] or self.y == goal[1]
        )

    def _is_blocked(self, wx, wy):
        """Return True if an idle rider occupies the waypoint (wx, wy)."""
        for other in globalvar.get_value("riders", []):
            if other is self:
                continue
            if other.state == IDLE and other.position == (wx, wy):
                return True
        return False

    def _step(self):
        """Advance up to ``speed`` units along the planned route this tick.

        The whole per-tick budget is spent along the route, including across
        corners. If an idle rider blocks a waypoint, the rider waits up to
        ``MAX_WAIT_TICKS`` ticks and then proceeds anyway to avoid deadlock.
        """
        budget = self.speed
        while budget > 0 and self._path:
            wx, wy = self._path[0]
            if self._is_blocked(wx, wy) and self._wait_ticks < MAX_WAIT_TICKS:
                self._wait_ticks += 1
                return
            self._wait_ticks = 0

            dx = wx - self.x
            dy = wy - self.y
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
                budget -= step
            elif dy != 0:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
                budget -= step

            if self.position == (wx, wy):
                self._path.pop(0)

    def reset_route(self):
        """Discard the planned route and blocking counters (error recovery)."""
        self._path = []
        self._wait_ticks = 0
        self.special_case = False

    def resume_route(self):
        """Re-plan the route for the active order after a state restore."""
        self.reset_route()
        if not self.orders:
            self.state = IDLE
            return
        order = self.orders[0]
        if self.state == PICKING_UP:
            self._set_route(order.res_pos)
        elif self.state == DELIVERING:
            self._set_route(order.cus_pos)

    def move(self):
        """Advance the rider by one tick.

        Handles all state transitions and their log entries:
            * IDLE with an order -> PICKING_UP ("accepted_order"); the rider
              starts moving toward the restaurant in the same tick.
            * PICKING_UP at the restaurant -> DELIVERING
              ("arrived_at_merchant").
            * DELIVERING at the customer -> IDLE ("delivered_to_customer"),
              the order is completed and removed from the rider's list.
        """
        if not self.orders:
            self.state = IDLE
            self._path = []
            self.special_case = False
            return

        order = self.orders[0]

        if self.state == IDLE:
            self.state = PICKING_UP
            order.status = "picking_up"
            self._add_log("accepted_order", order.id)
            self._set_route(order.res_pos)

        if self._path:
            self._step()
            return

        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.status = "delivering"
            self._add_log("arrived_at_merchant", order.id)
            self._set_route(order.cus_pos)
            return

        # DELIVERING and the route is finished: order is delivered.
        order.complete(_now())
        self._add_log("delivered_to_customer", order.id)
        self.orders.pop(0)
        self.state = IDLE
        self.special_case = False
        self._path = []
        logger.debug("Rider %s delivered order %s", self.rider_id, order.id)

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


def recruit_rider():
    """Create a new rider if funds and capacity allow.

    Deducts ``RIDER_COST`` from system funds, increments the rider ID counter
    and appends the new rider to the global rider list.

    Returns:
        The new Rider, or None if funds are insufficient or the fleet is full.
    """
    funds = globalvar.get_value("funds", 0)
    riders = globalvar.get_value("riders", [])
    if funds < RIDER_COST or len(riders) >= MAX_RIDERS:
        return None
    globalvar.set_value("funds", funds - RIDER_COST)
    rider_id = globalvar.get_value("rider_id_counter", 0) + 1
    globalvar.set_value("rider_id_counter", rider_id)
    rider = Rider(rider_id)
    riders.append(rider)
    logger.info("Recruited rider %s (funds now %s)", rider_id, funds - RIDER_COST)
    return rider


def dismiss_rider(rider_id):
    """Remove an idle rider with no orders from the fleet.

    Returns:
        True if the rider was removed, False otherwise.
    """
    riders = globalvar.get_value("riders", [])
    for rider in riders:
        if rider.rider_id == rider_id and rider.state == IDLE and not rider.orders:
            riders.remove(rider)
            return True
    return False
