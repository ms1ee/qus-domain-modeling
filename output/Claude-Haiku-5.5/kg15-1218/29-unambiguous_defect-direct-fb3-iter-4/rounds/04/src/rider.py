"""Rider model: state machine and tick-based movement along streets.

State machine:

* Idle (0) -> Picking up (1): an assigned order is accepted.
* Picking up (1) -> Delivering (2): the rider reaches the restaurant.
* Delivering (2) -> Idle (0): the rider reaches the customer.

Conflict handling: riders do not block each other, so no deadlock can occur.
Riders may share a point; the display shows each rider by its id.
"""

import logging

import config as cfg
import globalvar
from path_planner import PathNotFoundError, PathPlanner, is_location

LOGGER = logging.getLogger("fooddispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Orders appended directly to rider.orders keep status "created";
# assign_to() sets "assigned". Both are acceptable for pickup.
_ACCEPTABLE_STATUSES = ("created", "assigned")

_PLANNER = PathPlanner()


def _spawn_point(rider_id):
    """Return a starting point on a road for a new rider.

    Per the PRD, points at integer hundreds are restaurant/customer locations
    and other points are roads. The spawn point has neither coordinate at an
    integer hundred, so it is a road point that is not a location. Riders are
    spread across the map in steps of one cell.

    Args:
        rider_id (int): Rider identifier.

    Returns:
        tuple[int, int]: A road point ``(50 + 100 * k, 50)``.
    """
    column = (rider_id - 1) % cfg.GRID_CELLS
    return column * cfg.CELL_SIZE + cfg.LATTICE_STEP, cfg.LATTICE_STEP


def _sign(value):
    """Return -1, 0 or 1 according to the sign of value."""
    return (value > 0) - (value < 0)


class Rider:
    """A delivery rider that moves along the street grid.

    Attributes:
        rider_id (int): Unique identifier.
        x (int): Current x coordinate.
        y (int): Current y coordinate.
        speed (int): Movement in units per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Active orders assigned to this rider.
        completed_orders (list[Order]): Orders delivered by this rider.
        special_case (bool): True while approaching a cell centre.
        path (list[tuple[int, int]]): Remaining route points.
        target (tuple[int, int] | None): Current destination.
        log (list[dict]): Status change history.
    """

    def __init__(self, rider_id, speed=None):
        """Create a rider on a road with an initial idle state.

        Args:
            rider_id (int): Unique rider identifier.
            speed (int | None): Optional speed; defaults to configuration.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = _spawn_point(self.rider_id)
        self.speed = int(speed) if speed else cfg.DEFAULT_RIDER_SPEED
        self.state = IDLE
        self.orders = []
        self.completed_orders = []
        self.special_case = False
        self.path = []
        self.target = None
        self.log = []
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current position as a tuple.

        Returns:
            tuple[int, int]: ``(x, y)``.
        """
        return self.x, self.y

    def state_name(self):
        """Return a readable name for the current state.

        Returns:
            str: Human-readable state name.
        """
        return STATE_NAMES.get(self.state, "unknown")

    def is_available(self):
        """Return True if the rider has no assigned orders.

        Returns:
            bool: True when the rider can take a new order.
        """
        return not self.orders

    def route_points(self):
        """Return the current position followed by the remaining route.

        Returns:
            list[tuple[int, int]]: Route points for display.
        """
        return [self.position] + list(self.path)

    def assign_order(self, order):
        """Append an order to this rider's list.

        Args:
            order (Order): Order already marked as assigned.
        """
        self.orders.append(order)

    def move(self):
        """Advance the rider by one tick.

        Accepts a new order when idle, moves along the planned path, and
        performs state transitions on arrival. Each call produces at most one
        arrival event.
        """
        if self.state == IDLE and not self._accept_next_order():
            return
        self._step()
        if not self.path and self.state != IDLE:
            self._arrive()

    def reset_to_safe_state(self):
        """Recover from an internal error by returning to a consistent state.

        Orders in progress are reverted to ``assigned`` so they will be
        re-accepted on a later tick.
        """
        self.path = []
        self.target = None
        self.special_case = False
        self.state = IDLE
        for order in self.orders:
            if order.status in ("picking_up", "delivering"):
                order.status = "assigned"
        LOGGER.warning("Rider %s reset to a safe state.", self.rider_id)

    def _current_order(self, status):
        """Return the first order with the given status, or None."""
        return next((o for o in self.orders if o.status == status), None)

    def _accept_next_order(self):
        """Accept the next pending order and plan the route to the restaurant.

        Returns:
            bool: True if an order was accepted.
        """
        order = next((o for o in self.orders
                      if o.status in _ACCEPTABLE_STATUSES), None)
        if order is None:
            return False
        try:
            path = _PLANNER.plan(self.position, order.res_pos)
        except PathNotFoundError as exc:
            LOGGER.error("Rider %s cannot accept order %s: %s",
                         self.rider_id, order.id, exc)
            return False
        order.status = "picking_up"
        self.state = PICKING_UP
        self.target = order.res_pos
        self.path = path
        self.special_case = _approach_flag(path)
        self._record("accepted_order", order.id)
        return True

    def _arrive(self):
        """Handle arrival at the current destination and transition state."""
        if self.state == PICKING_UP:
            order = self._current_order("picking_up")
            if order is None:
                self.reset_to_safe_state()
                return
            try:
                path = _PLANNER.plan(self.position, order.cus_pos)
            except PathNotFoundError as exc:
                LOGGER.error("Rider %s cannot route to customer: %s",
                             self.rider_id, exc)
                return
            order.status = "delivering"
            self.state = DELIVERING
            self.target = order.cus_pos
            self.path = path
            self.special_case = _approach_flag(path)
            self._record("arrived_at_merchant", order.id)
        elif self.state == DELIVERING:
            order = self._current_order("delivering")
            if order is None:
                self.reset_to_safe_state()
                return
            self._record("delivered_to_customer", order.id)
            order.complete(globalvar.get_value("tick", 0))
            self.orders.remove(order)
            self.completed_orders.append(order)
            funds = globalvar.get_value("funds", 0)
            globalvar.set_value("funds", funds + cfg.DELIVERY_FEE)
            self.state = IDLE
            self.target = None
            self.path = []
            self.special_case = False

    def _step(self):
        """Move along the planned path using up to ``speed`` units."""
        budget = self.speed
        while budget > 0 and self.path:
            next_x, next_y = self.path[0]
            dx = next_x - self.x
            dy = next_y - self.y
            dist = abs(dx) + abs(dy)
            if dist <= budget:
                self.x, self.y = next_x, next_y
                self.path.pop(0)
                budget -= dist
            else:
                self.x += _sign(dx) * budget
                self.y += _sign(dy) * budget
                budget = 0
        self.special_case = _approach_flag(self.path)

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log.

        Args:
            event (str): Event name.
            order_id (int | None): Related order identifier.
        """
        self.log.append({
            "time": globalvar.get_value("tick", 0),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        if len(self.log) > cfg.MAX_RIDER_LOG:
            del self.log[:-cfg.MAX_RIDER_LOG]


def _approach_flag(path):
    """Return True when the next step enters a cell centre (special case).

    Args:
        path (list[tuple[int, int]]): Remaining route.

    Returns:
        bool: Special-case flag.
    """
    return bool(path) and is_location(path[0])
