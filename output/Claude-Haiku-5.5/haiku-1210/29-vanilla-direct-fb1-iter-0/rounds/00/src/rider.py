"""Rider model: state machine, grid movement and order bookkeeping.

State machine:
    IDLE (0)        -> PICKING_UP (1)  when an order is accepted
    PICKING_UP (1)  -> DELIVERING (2)  on arrival at the restaurant
    DELIVERING (2)  -> IDLE (0)        on delivery to the customer

Log entries (``rider.log``) are dictionaries with the keys ``"event"`` and
``"order_id"``. ``rider.history`` holds richer records that also include the
tick, position and state.
"""

import logging

import constants as C
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

_planner = PathPlanner()


class Rider:
    """A delivery rider that moves on the grid and fulfils orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current integer position.
        speed: Movement budget per tick, in units.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: Flag set when the rider is off-road or lies directly
            above/below/beside its current target.
        route: Remaining waypoints of the current leg.
        log: List of ``{"event", "order_id"}`` dictionaries.
        history: Detailed status-change records.
    """

    def __init__(self, rider_id, x=C.RIDER_START_X, y=C.RIDER_START_Y,
                 speed=C.RIDER_SPEED):
        """Create a rider.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (default 435).
            y: Initial y coordinate (default 385).
            speed: Units moved per tick (default 10).
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = C.STATE_IDLE
        self.orders = []
        self.special_case = not PathPlanner.is_street_point(self.x, self.y)
        self.route = []
        self.log = []
        self.history = []
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def position(self):
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Return a human readable state name."""
        return C.STATE_NAMES.get(self.state, "unknown")

    def current_order(self):
        """Return the active order (``orders[0]``) or None."""
        return self.orders[0] if self.orders else None

    def is_idle(self):
        """Return True when the rider has no state and no queued orders."""
        return self.state == C.STATE_IDLE and not self.orders

    # ------------------------------------------------------------------
    # Assignment
    # ------------------------------------------------------------------
    def add_order(self, order):
        """Assign ``order`` to this rider by appending it to ``orders``."""
        self.orders.append(order)
        order.assign_to(self.rider_id)

    # ------------------------------------------------------------------
    # Simulation
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick.

        Handles state transitions, movement within the speed budget and the
        arrival/delivery events.

        Returns:
            True if the rider had work to do, False if it stayed idle.
        """
        if self.state == C.STATE_IDLE:
            if not self.orders:
                return False
            self._accept(self.orders[0])

        budget = self.speed
        while budget > 0 and self.state != C.STATE_IDLE:
            if self.route:
                budget = self._advance(budget)
                continue
            if self.state == C.STATE_PICKING_UP:
                self._arrive_merchant()
            elif self.state == C.STATE_DELIVERING:
                self._deliver()
        return True

    def _advance(self, budget):
        """Move along ``self.route`` using at most ``budget`` units.

        Movement is axis-aligned: the rider moves along x first and then y
        towards each waypoint.

        Returns:
            The unused budget. Either it is zero or the route is empty.
        """
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            if (self.x, self.y) == (tx, ty):
                self.route.pop(0)
                continue
            dx = tx - self.x
            if dx != 0:
                step = min(abs(dx), budget)
                self.x += step if dx > 0 else -step
                budget -= step
            dy = ty - self.y
            if dy != 0 and budget > 0:
                step = min(abs(dy), budget)
                self.y += step if dy > 0 else -step
                budget -= step
            if (self.x, self.y) == (tx, ty):
                self.route.pop(0)
        return budget

    def _update_special_case(self, target):
        """Refresh ``special_case`` for the given target point."""
        off_road = not PathPlanner.is_street_point(self.x, self.y)
        aligned = self.x == target[0] or self.y == target[1]
        self.special_case = off_road or aligned

    def _accept(self, order):
        """Transition IDLE -> PICKING_UP for ``order``."""
        self.state = C.STATE_PICKING_UP
        order.status = "picking_up"
        self.route = _planner.plan(self.position, order.res_pos)
        self._update_special_case(order.res_pos)
        self._record("accepted_order", order.id)
        logger.debug("Rider %d accepted order %d", self.rider_id, order.id)

    def _arrive_merchant(self):
        """Transition PICKING_UP -> DELIVERING on reaching the restaurant."""
        order = self.current_order()
        if order is None:
            self._reset_idle()
            return
        self.state = C.STATE_DELIVERING
        order.status = "delivering"
        self.route = _planner.plan(self.position, order.cus_pos)
        self._update_special_case(order.cus_pos)
        self._record("arrived_at_merchant", order.id)

    def _deliver(self):
        """Transition DELIVERING -> IDLE, completing the active order."""
        if not self.orders:
            self._reset_idle()
            return
        order = self.orders.pop(0)
        order.complete(globalvar.get_value("time", 0))
        self._record("delivered_to_customer", order.id)
        self._reset_idle()

    def _reset_idle(self):
        """Return the rider to the idle state and clear its route."""
        self.state = C.STATE_IDLE
        self.route = []
        self.special_case = not PathPlanner.is_street_point(self.x, self.y)

    def _record(self, event, order_id):
        """Append an entry to ``log`` and ``history``."""
        self.log.append({"event": event, "order_id": order_id})
        self.history.append({
            "time": globalvar.get_value("time", 0),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={self.state_name}, orders={len(self.orders)})")
