"""Rider model: state machine, street-based movement and status logging."""

import logging

from path_planner import PathPlanner

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

DEFAULT_X = 435
DEFAULT_Y = 385
DEFAULT_SPEED = 10


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id (int): Unique identifier.
        x, y (int): Current coordinates.
        speed (int): Movement units per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Assigned orders; the first is in progress.
        special_case (bool): True while moving along a straight line to the
            target (target directly above/below or left/right).
        route (list[tuple[int, int]]): Remaining waypoints.
        ticks (int): The rider's own clock, incremented by each ``move()``.
        log (list[dict]): Status-change records with keys "time", "event",
            "order_id", "rider_id", "x", "y", "state".
    """

    def __init__(self, rider_id):
        """Create a rider at the default road position, idle.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = rider_id
        self.x = DEFAULT_X
        self.y = DEFAULT_Y
        self.speed = DEFAULT_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.ticks = 0
        self.distance_travelled = 0
        self.planner = PathPlanner()
        self.log = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # helpers
    # ------------------------------------------------------------------
    def position(self):
        """Return the current (x, y) position."""
        return (self.x, self.y)

    def align_clock(self, tick):
        """Set the rider's clock to the system tick (used at recruitment).

        Args:
            tick: Current simulated tick of the system.
        """
        self.ticks = tick
        if self.log:
            self.log[0]["time"] = tick

    def _record(self, event, order_id):
        """Append a status record to the log and return it."""
        entry = {
            "time": self.ticks,
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %d: %s (order %s)", self.rider_id, event,
                     order_id)
        return entry

    def current_target(self):
        """Return the coordinate the rider is heading to, or None."""
        if not self.orders:
            return None
        order = self.orders[0]
        if self.state == STATE_DELIVERING:
            return order.cus_pos
        return order.res_pos

    def _plan_route(self):
        """Plan the route to the current target."""
        target = self.current_target()
        if target is None:
            self.route = []
            self.special_case = False
            return
        self.route = self.planner.plan(self.position(), target)
        self.special_case = self.planner.is_special_case(self.position(),
                                                         target)

    def _become_idle(self):
        """Release the rider back to the idle pool."""
        self.state = STATE_IDLE
        self.route = []
        self.special_case = False

    # ------------------------------------------------------------------
    # movement and state transitions
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick.

        Each tick the rider travels up to ``speed`` units along the planned
        street route (right-angle turns are taken within the same tick).
        Handles the transitions idle -> picking up (order accepted),
        picking up -> delivering (arrived at restaurant) and
        delivering -> idle or picking up (order delivered).
        """
        self.ticks += 1
        if not self.orders:
            self._become_idle()
            return

        if self.state == STATE_IDLE:
            self.state = STATE_PICKING_UP
            self._plan_route()
            self._record("accepted_order", self.orders[0].id)

        self._advance()
        if not self.route:
            self._arrive()

    def _advance(self):
        """Move up to ``speed`` units along the planned waypoints."""
        budget = self.speed
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                self.route.pop(0)
                continue
            step = min(budget, dist)
            move_x = min(step, abs(dx))
            self.x += move_x if dx > 0 else -move_x
            move_y = min(step - move_x, abs(dy))
            self.y += move_y if dy > 0 else -move_y
            budget -= step
            self.distance_travelled += step
            if self.x == tx and self.y == ty:
                self.route.pop(0)

    def _arrive(self):
        """Handle reaching the current target."""
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            self._record("arrived_at_merchant", self.orders[0].id)
            self._plan_route()
        elif self.state == STATE_DELIVERING:
            order = self.orders.pop(0)
            order.complete(self.ticks)
            self._record("delivered_to_customer", order.id)
            if self.orders:
                self.state = STATE_PICKING_UP
                self._plan_route()
                self._record("accepted_order", self.orders[0].id)
            else:
                self._become_idle()

    def check_state(self):
        """Verify and repair internal state consistency.

        Returns:
            str | None: A description of the repair performed, or None.
        """
        if self.state not in (STATE_IDLE, STATE_PICKING_UP, STATE_DELIVERING):
            self._become_idle()
            return f"Rider R{self.rider_id} had invalid state; reset to idle"
        if not self.orders and self.state != STATE_IDLE:
            self._become_idle()
            return f"Rider R{self.rider_id} had no orders; reset to idle"
        return None

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [o.id for o in self.orders],
            "log": list(self.log),
        }
