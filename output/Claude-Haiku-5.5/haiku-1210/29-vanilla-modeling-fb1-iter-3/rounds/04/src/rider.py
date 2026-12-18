"""Rider model: state machine, movement and event logging."""

import logging

import config
import globalvar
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

_PLANNER = PathPlanner()


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Orders are assigned by appending them to ``orders``. The first order in
    the list is the active one. State transitions happen inside ``move()``:

        Idle (0) -> Picking Up (1) when an order is accepted,
        Picking Up (1) -> Delivering (2) on reaching the restaurant,
        Delivering (2) -> Idle (0) on delivery (or to Picking Up for the
        next queued order).

    Attributes:
        rider_id (int): Unique identifier.
        x, y (int): Current position.
        speed (int): Units moved per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Assigned orders, active order first.
        special_case (bool): True while moving vertically toward a target
            that is directly above or below.
        path (list[tuple[int, int]]): Remaining waypoints.
        log (list[dict]): Event entries with keys "event", "order_id",
            "time", "rider_id", "state", "x", "y".
    """

    def __init__(self, rider_id):
        """Create a rider at the spawn point in the idle state.

        Args:
            rider_id (int): Unique rider identifier.
        """
        self.rider_id = rider_id
        self.x = config.RIDER_SPAWN_X
        self.y = config.RIDER_SPAWN_Y
        self.speed = config.RIDER_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.log = []
        self._record("spawn", None)

    @property
    def position(self):
        """tuple[int, int]: Current (x, y) position."""
        return (self.x, self.y)

    def is_idle(self):
        """Return True if the rider is idle and has no assigned orders.

        Returns:
            bool: Availability flag.
        """
        return self.state == STATE_IDLE and not self.orders

    def current_target(self):
        """Return the destination for the current state.

        Returns:
            tuple[int, int] | None: Restaurant when picking up, customer when
            delivering, otherwise None.
        """
        if not self.orders:
            return None
        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            return (order.restaurant_x, order.restaurant_y)
        if self.state == STATE_DELIVERING:
            return (order.customer_x, order.customer_y)
        return None

    def move(self):
        """Advance the rider by one tick.

        Starts a pickup for a newly accepted order, plans a path if the rider
        has a target but no route (for example after a state was set
        externally), moves up to ``speed`` units along the path, and
        processes arrivals at the restaurant or customer within the same tick.
        """
        if not self.orders:
            if self.state != STATE_IDLE:
                logger.warning(
                    "Rider %s had state %s without orders; resetting to idle",
                    self.rider_id,
                    self.state,
                )
                self.state = STATE_IDLE
                self.path = []
                self.special_case = False
            return

        if self.state == STATE_IDLE:
            self._start_pickup()

        self._ensure_path()
        self._advance()
        self._check_arrival()

    def _now(self):
        """Return the current simulated tick.

        Returns:
            int: Simulated time from the global store.
        """
        value = globalvar.get_value("simulated_time")
        return int(value) if value is not None else 0

    def _record(self, event, order_id):
        """Append an event entry to the rider log.

        Args:
            event (str): Event name.
            order_id (int | None): Related order identifier.

        Returns:
            dict: The recorded entry.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "state": self.state,
            "x": self.x,
            "y": self.y,
        }
        self.log.append(entry)
        logger.debug("Rider %s %s order=%s", self.rider_id, event, order_id)
        return entry

    def _start_pickup(self):
        """Transition from idle to picking up the first queued order."""
        self.state = STATE_PICKING_UP
        order = self.orders[0]
        order.mark_picking_up()
        self.path = _PLANNER.plan(self.position, self.current_target())
        self._record("accepted_order", order.id)

    def _ensure_path(self):
        """Plan a route to the current target if none is set but one is needed."""
        if self.path:
            return
        target = self.current_target()
        if target is not None and self.position != target:
            self.path = _PLANNER.plan(self.position, target)

    def _drop_reached_waypoints(self):
        """Remove leading waypoints that the rider already stands on."""
        while self.path and self.path[0] == self.position:
            self.path.pop(0)

    def _advance(self):
        """Move along the planned path using the available speed budget.

        Waypoints are removed as soon as they are reached so that arrival
        is detected in the same tick the destination is reached.
        """
        budget = self.speed
        self._drop_reached_waypoints()
        while budget > 0 and self.path:
            wx, wy = self.path[0]
            if self.x != wx:
                step = min(budget, abs(wx - self.x))
                self.x += step if wx > self.x else -step
                self.special_case = False
            else:
                step = min(budget, abs(wy - self.y))
                self.y += step if wy > self.y else -step
                # Moving straight up or down toward a target in the same column.
                self.special_case = True
            budget -= step
            if self.position == (wx, wy):
                self.path.pop(0)

    def _check_arrival(self):
        """Process arrival at the current target, if reached."""
        self._drop_reached_waypoints()
        if self.path or not self.orders:
            return
        target = self.current_target()
        if target is None or self.position != target:
            return

        order = self.orders[0]
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.mark_delivering()
            self.path = _PLANNER.plan(
                self.position, (order.customer_x, order.customer_y)
            )
            self._record("arrived_at_merchant", order.id)
            self._check_arrival()
        elif self.state == STATE_DELIVERING:
            finished = self.orders.pop(0)
            finished.complete(self._now())
            self._record("delivered_to_customer", finished.id)
            self.special_case = False
            if self.orders:
                self._start_pickup()
                self._check_arrival()
            else:
                self.state = STATE_IDLE
                self.path = []

    def to_dict(self):
        """Return a JSON-serializable snapshot of the rider.

        Returns:
            dict: Rider attributes, assigned order ids and event log.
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
