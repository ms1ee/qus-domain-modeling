"""Rider model: state machine, street-based movement, and event logging."""

import logging

from globalvar import get_value, set_value
from path_planner import PathPlanner, snap_to_lattice
from settings import (CELL_SIZE, DEFAULT_CONFIG, GRID_DIM, RIDER_SPEEDS,
                      STATE_DELIVERING, STATE_IDLE, STATE_NAMES,
                      STATE_PICKING_UP)

logger = logging.getLogger(__name__)

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


def is_location_point(x, y):
    """Return True if (x, y) is an integer-hundred point.

    Per the PRD, integer-hundred points (e.g. 100, 200) are restaurant and
    customer locations. Every other point on the map is a road point.
    """
    return x % CELL_SIZE == 0 and y % CELL_SIZE == 0


def default_spawn_point(rider_id):
    """Return a deterministic road point for a new rider.

    The spawn point is a grid cell centre such as (50, 50). Cell centres are
    not integer-hundred points, so they are road points under the PRD rule,
    and all four of their neighbours lie on streets.

    Args:
        rider_id: Positive rider identifier.

    Returns:
        tuple[int, int]: A road point (x = 50 + 100c, y = 50 + 100r).
    """
    slots = GRID_DIM * GRID_DIM
    index = (rider_id - 1) % slots
    col = index % GRID_DIM
    row = index // GRID_DIM
    half = CELL_SIZE // 2
    return col * CELL_SIZE + half, row * CELL_SIZE + half


def _current_tick():
    """Return the current simulation tick."""
    return get_value("time") or 0


def _sign(value):
    """Return -1, 0, or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class Rider:
    """A delivery rider that travels along streets and serves orders.

    Core attributes:
        rider_id (int): Unique identifier.
        x, y (int): Current position on the map.
        speed (int): Movement speed in units per tick.
        state (int): 0 idle, 1 picking up, 2 delivering.
        orders (list[Order]): Assigned orders; the first is the active one.
        special_case (bool): True while the rider stands at a restaurant or
            customer location (a handover in progress).
        log (list[dict]): Status change history with keys including "event"
            and "order_id".
    """

    def __init__(self, rider_id, speed=None, start=None):
        """Create a rider on a road.

        Args:
            rider_id: Unique positive identifier.
            speed: Optional speed override (units/tick).
            start: Optional (x, y) road point; defaults to a cell centre
                chosen from the rider ID.

        Raises:
            ValueError: If the start point is an integer-hundred (location)
                point, or the speed is not positive.
        """
        self.rider_id = int(rider_id)
        spawn = start if start is not None else default_spawn_point(
            self.rider_id)
        self.x = snap_to_lattice(spawn[0])
        self.y = snap_to_lattice(spawn[1])
        if is_location_point(self.x, self.y):
            raise ValueError(
                f"rider #{self.rider_id} must start on a road, not on a "
                f"location point, got ({self.x}, {self.y})")
        if speed is None:
            speed = RIDER_SPEEDS[(self.rider_id - 1) % len(RIDER_SPEEDS)]
        if int(speed) <= 0:
            raise ValueError("rider speed must be positive")
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.total_distance = 0
        self.log = []
        self._planner = PathPlanner()
        self._path = []
        self._record(EVENT_SPAWN, None)

    # ------------------------------------------------------------------
    # Properties and helpers
    # ------------------------------------------------------------------
    @property
    def position(self):
        """Current (x, y) position."""
        return self.x, self.y

    @property
    def state_name(self):
        """Human readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    @property
    def current_order(self):
        """The order currently being served, or None."""
        return self.orders[0] if self.orders else None

    def route_to(self, target):
        """Return the street route from the current position to ``target``.

        Returns:
            list[tuple[int, int]] | None: Waypoints (see PathPlanner.plan).
        """
        return self._planner.plan((self.x, self.y), target)

    def reset_to_idle(self):
        """Clear movement state and return the rider to the idle state."""
        self.state = STATE_IDLE
        self.special_case = False
        self._path = []

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "total_distance": self.total_distance,
        }

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={self.state_name}, orders={len(self.orders)})")

    # ------------------------------------------------------------------
    # Simulation tick
    # ------------------------------------------------------------------
    def move(self):
        """Advance the rider by one tick.

        The rider moves exactly ``speed`` units along its route (less only
        when it reaches the end of a leg). Handles idle -> picking up (order
        accepted), picking up -> delivering (arrived at restaurant), and
        delivering -> idle or the next order (delivered to customer).
        """
        if not self.orders:
            if self.state != STATE_IDLE or self._path:
                self.reset_to_idle()
            return

        if self.state == STATE_IDLE:
            self._start_order(self.orders[0])

        if self._path:
            self._travel()

        while not self._path and self.orders:
            if self.state == STATE_PICKING_UP:
                self._arrive_at_merchant(self.orders[0])
            elif self.state == STATE_DELIVERING:
                self._deliver_current_order()
            else:
                break

    # ------------------------------------------------------------------
    # Internal state transitions
    # ------------------------------------------------------------------
    def _start_order(self, order):
        """Accept ``order`` and head to the restaurant (idle -> picking up)."""
        self.state = STATE_PICKING_UP
        order.mark_picking_up()
        self._record(EVENT_ACCEPTED, order.id)
        self._plan_leg(order.res_pos)

    def _arrive_at_merchant(self, order):
        """Handle arrival at the restaurant (picking up -> delivering)."""
        order.mark_picked_up(_current_tick())
        self.state = STATE_DELIVERING
        self.special_case = True
        self._record(EVENT_ARRIVED_MERCHANT, order.id)
        self._plan_leg(order.cus_pos)

    def _deliver_current_order(self):
        """Handle delivery to the customer and release the rider."""
        order = self.orders.pop(0)
        order.complete(_current_tick())
        self.special_case = True
        self._record(EVENT_DELIVERED, order.id)
        self._credit_delivery_fee()
        self._path = []
        if self.orders:
            self._start_order(self.orders[0])
        else:
            self.state = STATE_IDLE
            self.special_case = False

    def _plan_leg(self, target):
        """Compute the route to ``target`` and store it as the active leg."""
        path = self._planner.plan((self.x, self.y), target)
        if path is None:
            logger.error("rider #%d found no route to %s", self.rider_id,
                         target)
            path = []
        self._path = list(path)
        if self._path:
            self.special_case = False

    def _travel(self):
        """Move exactly ``speed`` units along the current route this tick.

        Each route segment is axis-aligned, so movement is performed along
        the single axis that still differs from the next waypoint.
        """
        remaining = self.speed
        while remaining > 0 and self._path:
            tx, ty = self._path[0]
            dx, dy = tx - self.x, ty - self.y
            if dx == 0 and dy == 0:
                self._path.pop(0)
                continue
            if dx != 0:
                step = min(remaining, abs(dx))
                self.x += _sign(dx) * step
            else:
                step = min(remaining, abs(dy))
                self.y += _sign(dy) * step
            self.total_distance += step
            remaining -= step
            if (self.x, self.y) == (tx, ty):
                self._path.pop(0)

    def _record(self, event, order_id):
        """Append a status change entry to the rider log."""
        self.log.append({
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    @staticmethod
    def _credit_delivery_fee():
        """Add the delivery fee to system funds."""
        config = get_value("config") or DEFAULT_CONFIG
        funds = get_value("funds") or 0
        set_value("funds", funds + config["delivery_fee"])
