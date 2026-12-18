"""Rider model: state machine, street-based movement and event logs."""

import logging

import config
import globalvar
from order_model import euclidean
from path_planner import PathPlanner

logger = logging.getLogger(__name__)


class Rider:
    """A delivery rider serving a queue of orders one stage at a time.

    State machine:
        IDLE (0)        -> PICKING_UP (1)  when an order is accepted
        PICKING_UP (1)  -> DELIVERING (2)  on arrival at the restaurant
        DELIVERING (2)  -> IDLE (0) or PICKING_UP (1) on delivery

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position.
        speed: Movement in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the one being served.
        special_case: Flag for special states. False at creation; set during
            movement when the rider stands off the street grid.
        distance_traveled: Total distance moved so far.
        log: List of event dicts with exactly the keys "event" and
            "order_id".
        detail_log: List of detailed event dicts with keys "time", "event",
            "order_id", "rider_id", "x", "y" and "state" (used for display).
    """

    def __init__(self, rider_id):
        """Create an idle rider at the default start location.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = rider_id
        self.x = config.RIDER_START_X
        self.y = config.RIDER_START_Y
        self.speed = config.RIDER_SPEED
        self.state = config.STATE_IDLE
        self.orders = []
        self.special_case = False
        self.distance_traveled = 0
        self.log = []
        self.detail_log = []
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    def _now(self):
        return globalvar.get_value("time", 0)

    def _record(self, event, order_id):
        """Append an event to both the event log and the detailed log."""
        self.log.append({"event": event, "order_id": order_id})
        self.detail_log.append({
            "time": self._now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _refresh_special_case(self):
        """Flag the rider when it stands at a non-street location."""
        self.special_case = not PathPlanner.is_road(self.x, self.y)

    def current_target(self):
        """Return the grid point the rider is heading to, or None if idle."""
        if self.state == config.STATE_IDLE or not self.orders:
            return None
        order = self.orders[0]
        if self.state == config.STATE_PICKING_UP:
            return order.res_pos
        return order.cus_pos

    def check_state(self):
        """Move an idle rider with queued work into the picking-up state."""
        if self.state == config.STATE_IDLE and self.orders:
            self.state = config.STATE_PICKING_UP
            self.orders[0].mark_picking_up()
            self._record("accepted_order", self.orders[0].id)

    def move(self, advance_clock=True):
        """Advance the rider by one tick.

        Applies state transitions, moves up to ``speed`` units along the
        street grid and handles arrival at the restaurant or customer.

        Args:
            advance_clock: If True (default), the global simulation clock
                is advanced by one tick after this step. The system passes
                False and advances the clock once for all riders.
        """
        try:
            self._process_tick()
        finally:
            if advance_clock:
                globalvar.set_value("time", self._now() + 1)

    def _process_tick(self):
        """Perform the state transition and movement for the current tick."""
        self.check_state()
        target = self.current_target()
        if target is None:
            return
        new_x, new_y, dist = PathPlanner.next_position(
            self.x, self.y, target[0], target[1], self.speed
        )
        self.x, self.y = new_x, new_y
        self.distance_traveled += dist
        self._refresh_special_case()
        if (self.x, self.y) == target:
            self._on_arrival()

    def _on_arrival(self):
        """Process arrival at the current target."""
        order = self.orders[0]
        if self.state == config.STATE_PICKING_UP:
            self.state = config.STATE_DELIVERING
            order.mark_delivering()
            self._record("arrived_at_merchant", order.id)
        elif self.state == config.STATE_DELIVERING:
            self._complete_current_order()

    def _complete_current_order(self):
        """Finish the current order, release the rider and queue the next."""
        order = self.orders.pop(0)
        order.complete(self._now())
        self._record("delivered_to_customer", order.id)
        self._reorder_remaining()
        self.state = config.STATE_IDLE
        self.check_state()

    def _reorder_remaining(self):
        """Re-sequence not-yet-picked orders by nearest restaurant first."""
        if len(self.orders) < 2:
            return
        self.orders = PathPlanner.nearest_order(
            self.position, self.orders, key=lambda o: o.res_pos
        )

    def recover(self):
        """Restore a consistent state after an unexpected error."""
        if not self.orders:
            self.state = config.STATE_IDLE
        elif self.state == config.STATE_IDLE:
            self.state = config.STATE_PICKING_UP
            self.orders[0].mark_picking_up()
        self._refresh_special_case()
        logger.warning("Rider %s state recovered to %s",
                       self.rider_id, self.state)

    def distance_to(self, point):
        """Return the Euclidean distance from the rider to ``point``."""
        return euclidean(self.x, self.y, point[0], point[1])
