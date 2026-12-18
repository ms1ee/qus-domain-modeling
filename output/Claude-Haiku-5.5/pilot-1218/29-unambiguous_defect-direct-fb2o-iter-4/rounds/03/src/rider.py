"""Rider model: state machine, movement and event logging.

State machine:
    Idle (0) -> Picking Up (1) when an order is accepted
    Picking Up (1) -> Delivering (2) on arrival at the restaurant
    Delivering (2) -> Idle (0) on delivery to the customer
"""

import logging

import globalvar
from grid import sign
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Initial attributes. Per the PRD, points at integer hundreds are restaurant /
# customer locations and every other point is a road, so the rider starts on
# the x = 400 street between two intersections (a road point, not a location).
INITIAL_X = 400
INITIAL_Y = 50
DEFAULT_SPEED = 10

MAX_WAIT_TICKS = 2
_planner = PathPlanner()


def _now():
    """Return the current simulated tick."""
    return globalvar.get_value("time") or 0


def _config(key, default):
    """Read a configuration value from the global store."""
    return (globalvar.get_value("config") or {}).get(key, default)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current X coordinate.
        y (int): Current Y coordinate.
        speed (int): Units moved per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Assigned orders; the first one is active.
        special_case (bool): True while waiting or bypassing a conflict.
        path (list[tuple[int, int]]): Remaining waypoints.
        log (list[dict]): Status change records.
    """

    def __init__(self, rider_id):
        """Create a rider on a road with a reasonable speed.

        Args:
            rider_id (int): Unique rider identifier.
        """
        self.rider_id = int(rider_id)
        self.x = INITIAL_X
        self.y = INITIAL_Y
        self.speed = DEFAULT_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.wait_ticks = 0
        self.log = []
        self._log_event("spawn", None)

    def _log_event(self, event, order_id):
        """Append a status change record to the rider log.

        Args:
            event (str): Event name.
            order_id (int | None): Related order ID.
        """
        entry = {
            "time": _now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("rider %d %s order=%s at (%d,%d)",
                    self.rider_id, event, order_id, self.x, self.y)

    def recover(self):
        """Reset transient movement state after an unexpected error.

        Returns:
            None
        """
        self.path = []
        self.wait_ticks = 0
        self.special_case = False
        self.state = STATE_IDLE
        logger.warning("rider %d recovered to idle", self.rider_id)

    def move(self):
        """Advance the rider by one tick, handling state transitions.

        Returns:
            None
        """
        if self.state != STATE_IDLE and not self.orders:
            self.recover()
        if self.state == STATE_IDLE:
            if not self.orders:
                return
            self._accept_order()
        if self.state in (STATE_PICKING_UP, STATE_DELIVERING):
            if self.path:
                self._advance()
            if not self.path:
                self._arrive()

    def _accept_order(self):
        """Start picking up the first assigned order."""
        order = self.orders[0]
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self.path = _planner.plan((self.x, self.y), order.res_pos, exclude=self)
        self.wait_ticks = 0
        self._log_event("accepted_order", order.id)

    def _arrive(self):
        """Handle arrival at the current destination."""
        if not self.orders:
            self.recover()
            return
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self.path = _planner.plan((self.x, self.y), order.cus_pos, exclude=self)
            self._log_event("arrived_at_merchant", order.id)
        elif self.state == STATE_DELIVERING:
            order.mark_completed(_now())
            self.orders.pop(0)
            self.state = STATE_IDLE
            self.path = []
            self.special_case = False
            fee = _config("delivery_fee", 300)
            globalvar.set_value("funds", (globalvar.get_value("funds") or 0) + fee)
            self._log_event("delivered_to_customer", order.id)

    def _is_blocked(self, target):
        """Check whether another moving rider occupies a target point.

        Args:
            target (tuple[int, int]): Waypoint to enter.

        Returns:
            bool: True if the point is occupied by another active rider.
        """
        riders = globalvar.get_value("riders") or []
        return any(r is not self and r.state != STATE_IDLE and (r.x, r.y) == target
                   for r in riders)

    def _advance(self):
        """Move along the path for up to ``speed`` units this tick.

        Conflicts with other riders cause a short wait; after
        ``MAX_WAIT_TICKS`` the rider bypasses the conflict to avoid deadlock.
        """
        budget = self.speed
        while budget > 0 and self.path:
            target = self.path[0]
            if (self.x, self.y) == target:
                self.path.pop(0)
                continue
            if self._is_blocked(target):
                if self.wait_ticks < MAX_WAIT_TICKS:
                    self.wait_ticks += 1
                    self.special_case = True
                    return
                logger.warning("rider %d bypasses conflict at %s",
                               self.rider_id, target)
                self.special_case = True
            dx = target[0] - self.x
            dy = target[1] - self.y
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += sign(dx) * step
            else:
                step = min(budget, abs(dy))
                self.y += sign(dy) * step
            budget -= step
            self.wait_ticks = 0
            self.special_case = False
            if (self.x, self.y) == target:
                self.path.pop(0)

    def to_dict(self):
        """Serialize the rider for persistence.

        Returns:
            dict: JSON-compatible representation.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
        }
