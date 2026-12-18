"""Rider model: state machine, movement and event logging.

State machine:
    IDLE (0) -> PICKING_UP (1) when an order is accepted,
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant,
    DELIVERING (2) -> IDLE (0) on arrival at the customer.

Each event is appended to ``Rider.log`` as a dictionary.
"""

import logging

import globalvar
from config import CONFIG
from order_model import STATUS_COMPLETED, STATUS_DELIVERING
from order_model import STATUS_PICKING_UP
from path_planner import PathPlanner

LOGGER = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}


def _current_tick():
    """Return the current simulated tick from the global store."""
    return globalvar.get_value("tick", 0)


class Rider:
    """A delivery rider moving on the street grid.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current position (lattice point on a road or location).
        speed: Movement budget in units per tick.
        state: IDLE, PICKING_UP or DELIVERING.
        orders: Assigned orders; ``orders[0]`` is the one in progress.
        special_case: True while the rider is waiting for a conflict or
            travelling directly above/below its target.
        path: Remaining lattice points to the current target.
        wait_ticks: Consecutive ticks spent waiting for a blocked node.
        log: List of event dictionaries with keys ``event``,
            ``order_id``, ``time``, ``rider_id``, ``x``, ``y`` and
            ``state``.
    """

    def __init__(self, rider_id):
        """Create an idle rider on a road and log its spawn event.

        Args:
            rider_id: Unique positive integer identifier.
        """
        self.rider_id = int(rider_id)
        self.speed = CONFIG["rider_speed"] * (1 + self.rider_id % 2)
        self.x, self.y = PathPlanner.spawn_point(self.rider_id)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.path = []
        self.wait_ticks = 0
        self.log = []
        self._record("spawn", None)

    @property
    def position(self):
        """Current position as a ``(x, y)`` tuple."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self):
        """Advance the rider by one tick.

        Handles state transitions, movement along the planned path and
        the arrival events at restaurant and customer.
        """
        tick = _current_tick()
        if self.state == IDLE:
            if not self.orders:
                return
            self._start_order(tick)
        if self.path:
            self._advance()
        if not self.path and self.state != IDLE:
            self._arrive(tick)

    def _record(self, event, order_id):
        """Append an event entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "time": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def _plan_to(self, target):
        """Plan a street path from the current position to ``target``."""
        self.path = PathPlanner.plan(self.position, target)
        self.special_case = PathPlanner.is_aligned(self.position, target)

    def _start_order(self, tick):
        """Accept the first queued order and head to the restaurant."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.status = STATUS_PICKING_UP
        self._record("accepted_order", order.id)
        LOGGER.info("Rider %d accepted order %d at tick %d",
                    self.rider_id, order.id, tick)
        self._plan_to(order.res_pos)

    def _is_occupied(self, node):
        """Return True if another rider currently stands on ``node``."""
        for other in globalvar.get_value("riders", []) or []:
            if other is not self and other.position == node:
                return True
        return False

    def _advance(self):
        """Move along the path using this tick's speed budget.

        If the next node is occupied by another rider, the rider waits up
        to ``max_wait_ticks`` ticks (conflict avoidance). After that it
        proceeds anyway, which breaks potential deadlocks.
        """
        step = CONFIG["step"]
        budget = self.speed
        max_wait = CONFIG["max_wait_ticks"]
        while self.path and budget >= step:
            next_node = self.path[0]
            if self._is_occupied(next_node):
                if self.wait_ticks < max_wait:
                    self.wait_ticks += 1
                    self.special_case = True
                    return
                LOGGER.debug("Rider %d forced through conflict at %s",
                             self.rider_id, next_node)
            self.wait_ticks = 0
            self.x, self.y = next_node
            del self.path[0]
            budget -= step
            if self.path:
                self.special_case = PathPlanner.is_aligned(
                    self.position, self.path[-1])
            else:
                self.special_case = False

    def _arrive(self, tick):
        """Handle arrival at the current target (restaurant or customer)."""
        if not self.orders:
            self.state = IDLE
            self.path = []
            return
        order = self.orders[0]
        if self.state == PICKING_UP:
            order.mark_picked_up(tick)
            order.status = STATUS_DELIVERING
            self.state = DELIVERING
            self._record("arrived_at_merchant", order.id)
            self._plan_to(order.cus_pos)
        elif self.state == DELIVERING:
            self._record("delivered_to_customer", order.id)
            order.complete(tick)
            funds = globalvar.get_value("funds", 0)
            globalvar.set_value("funds", funds + CONFIG["delivery_fee"])
            self.orders.pop(0)
            self.state = IDLE
            self.path = []
            self.special_case = False
            self.wait_ticks = 0
            LOGGER.info("Rider %d delivered order %d at tick %d",
                        self.rider_id, order.id, tick)

    def reset(self):
        """Return the rider to a clean idle state, keeping its orders.

        Used by the system to recover from unexpected exceptions.
        """
        self.state = IDLE
        self.path = []
        self.special_case = False
        self.wait_ticks = 0
        for order in self.orders:
            if order.status != STATUS_COMPLETED:
                order.status = "assigned"
