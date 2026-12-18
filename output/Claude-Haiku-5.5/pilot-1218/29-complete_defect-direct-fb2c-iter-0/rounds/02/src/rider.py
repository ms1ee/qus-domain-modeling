"""Rider model: state machine, order handling, movement and event logging.

Rider states:
    0 (IDLE)        available for new orders
    1 (PICKING_UP)  en route to the restaurant
    2 (DELIVERING)  en route to the customer
"""

import logging

import globalvar
from config import get_setting
from path_planner import PathPlanner, cell_center, is_aligned

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}
START_POSITION = (435, 385)
_PLANNER = PathPlanner()


def find_rider(rider_id):
    """Look up a rider in the global rider list.

    Args:
        rider_id (int): Rider identifier.

    Returns:
        Rider | None: The matching rider or None.
    """
    for rider in globalvar.get_value("riders", []) or []:
        if rider.rider_id == rider_id:
            return rider
    return None


class OrderQueue(list):
    """List of a rider's orders that reacts to every appended order.

    Appending an order (directly or through ``Order.assign_to``) notifies the
    owning rider, which accepts the order and updates its state.
    """

    def __init__(self, owner):
        """Create an empty queue bound to a rider.

        Args:
            owner (Rider): Rider that owns this queue.
        """
        super().__init__()
        self._owner = owner

    def append(self, order):
        """Append an order and let the owner accept it.

        Args:
            order (Order): Order being assigned.
        """
        super().append(order)
        self._owner.on_order_accepted(order)


class Rider:
    """A delivery rider that moves on the grid and serves orders in sequence.

    Attributes:
        rider_id (int): Unique identifier.
        x, y (int): Current position in map coordinates.
        speed (int): Movement budget in units per tick.
        state (int): One of IDLE, PICKING_UP, DELIVERING.
        orders (OrderQueue): Assigned orders; ``orders[0]`` is the active one.
        special_case (bool): True when the current leg runs straight along a street.
        path (list[tuple[int, int]]): Remaining waypoints of the current leg.
        log (list[dict]): Status-change records with keys ``event``, ``order_id``,
            ``time``, ``x``, ``y`` and ``state``.
    """

    def __init__(self, rider_id, x=START_POSITION[0], y=START_POSITION[1], speed=None):
        """Create a new idle rider.

        Args:
            rider_id (int): Unique identifier.
            x (int): Initial x coordinate.
            y (int): Initial y coordinate.
            speed (int | None): Speed in units per tick; defaults to the
                configured ``default_speed``.
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        if speed is None:
            speed = get_setting("default_speed")
        self.speed = max(1, int(speed))
        self.state = IDLE
        self.orders = OrderQueue(self)
        self.special_case = False
        self.path = []
        self.wait_ticks = 0
        self.log = []
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Properties and helpers
    # ------------------------------------------------------------------ #
    @property
    def position(self):
        """Return the current position as an ``(x, y)`` tuple."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def destination(self):
        """Return the target point of the active leg, or None when idle."""
        if not self.orders:
            return None
        order = self.orders[0]
        if self.state == PICKING_UP:
            return order.res_pos
        if self.state == DELIVERING:
            return order.cus_pos
        return None

    def _now(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick", 0)

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("Rider %s: %s (order %s)", self.rider_id, event, order_id)

    def _occupied_points(self):
        """Return positions of other riders that are currently moving."""
        riders = globalvar.get_value("riders", []) or []
        return {
            rider.position
            for rider in riders
            if rider is not self and rider.state != IDLE
        }

    def _set_path(self, target):
        """Plan a route from the current position to ``target``.

        If the rider is not on a cell center, it first moves to the center of
        its current cell (a snap waypoint), then follows the street grid.
        """
        origin = self.position
        snap = (cell_center(self.x), cell_center(self.y))
        if snap == origin:
            path = _PLANNER.plan(origin, target)
        else:
            remainder = _PLANNER.plan(snap, target)
            path = None if remainder is None else [snap] + remainder
        if path is None:
            logger.error("Rider %s could not plan a route to %s", self.rider_id, target)
            path = []
        self.path = path
        self.special_case = is_aligned(origin, target) and origin != target
        self.wait_ticks = 0

    # ------------------------------------------------------------------ #
    # State transitions
    # ------------------------------------------------------------------ #
    def on_order_accepted(self, order):
        """Handle a newly assigned order (called whenever an order is appended).

        An idle rider starts the pickup leg immediately (Idle -> Picking Up).
        A busy rider queues the order for later.

        Args:
            order (Order): The order that was appended to ``self.orders``.

        Returns:
            None
        """
        self._record("accepted_order", order.id)
        if self.state == IDLE:
            self._begin_pickup()

    def _begin_pickup(self):
        """Switch to the pickup leg for the active order."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.status = "picking_up"
        order.rider_id = self.rider_id
        self._set_path(order.res_pos)

    def _arrive(self):
        """Process arrivals at the current leg's destination.

        Pickup arrival moves the rider to DELIVERING; delivery arrival completes
        the order and either starts the next queued order or returns to IDLE.
        """
        while self.state != IDLE and self.orders and not self.path:
            order = self.orders[0]
            if self.state == PICKING_UP:
                self._record("arrived_at_merchant", order.id)
                self.state = DELIVERING
                order.status = "delivering"
                self._set_path(order.cus_pos)
            else:
                self._complete_current()

    def _complete_current(self):
        """Finish the active order (Delivering -> Idle, or next pickup)."""
        order = self.orders.pop(0)
        self._record("delivered_to_customer", order.id)
        order.mark_completed(self._now())
        fee = get_setting("order_fee")
        globalvar.set_value("funds", globalvar.get_value("funds", 0) + fee)
        if self.orders:
            self._begin_pickup()
        else:
            self.state = IDLE
            self.path = []
            self.special_case = False
            self.wait_ticks = 0

    def resync(self):
        """Repair inconsistent rider state after an error.

        Returns:
            list[str]: Descriptions of the repairs performed.
        """
        issues = []
        if self.state not in STATE_NAMES:
            issues.append(f"rider {self.rider_id}: invalid state {self.state}; reset to idle")
            self.state = IDLE
        if not self.orders:
            if self.state != IDLE:
                issues.append(f"rider {self.rider_id}: busy without orders; reset to idle")
                self.state = IDLE
            if self.path or self.special_case:
                self.path = []
                self.special_case = False
        elif self.state == IDLE:
            issues.append(f"rider {self.rider_id}: queued order found; pickup restarted")
            self._begin_pickup()
        elif not self.path and self.destination() is not None and self.position != self.destination():
            issues.append(f"rider {self.rider_id}: route recomputed")
            self._set_path(self.destination())
        return issues

    # ------------------------------------------------------------------ #
    # Movement
    # ------------------------------------------------------------------ #
    def move(self):
        """Advance the rider by one tick.

        The rider spends up to ``speed`` units along its planned street route.
        If the next cell is occupied by another moving rider, it waits and
        tries to reroute; after ``max_wait_ticks`` it proceeds anyway to avoid
        deadlock. Arrivals trigger state transitions in the same tick.

        Returns:
            None
        """
        if not self.orders:
            return
        if self.state == IDLE:
            # Safety net: queued orders on an idle rider start their pickup.
            self._begin_pickup()
        if not self.path:
            self._arrive()
            return

        max_wait = get_setting("max_wait_ticks")
        occupied = self._occupied_points()
        if self.path[0] in occupied and self.wait_ticks < max_wait:
            self.wait_ticks += 1
            goal = self.destination()
            if goal is None:
                return
            alternative = _PLANNER.plan(self.position, goal, blocked=occupied)
            if alternative is None:
                return
            self.path = alternative
            if not self.path or self.path[0] in occupied:
                return

        budget = self.speed
        moved = 0
        while budget > 0 and self.path:
            target_x, target_y = self.path[0]
            dx = target_x - self.x
            dy = target_y - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = target_x, target_y
                self.path.pop(0)
                budget -= dist
                moved += dist
                if self.path and self.path[0] in occupied and self.wait_ticks < max_wait:
                    break
            else:
                step_x = min(budget, abs(dx))
                if dx:
                    self.x += step_x if dx > 0 else -step_x
                budget -= step_x
                moved += step_x
                step_y = min(budget, abs(dy))
                if dy:
                    self.y += step_y if dy > 0 else -step_y
                budget -= step_y
                moved += step_y
                break

        if moved:
            self.wait_ticks = 0
            self.orders[0].distance_travelled += moved
        if not self.path and self.state != IDLE:
            self._arrive()
