"""Rider model: state machine, order tracking and street movement."""

import logging
import random

import globalvar
from config import PARAMS
from path_planner import PathPlanner, manhattan

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

# Order statuses used by the rider state machine (see order_model).
_PENDING = "pending"
_ASSIGNED = "assigned"
_ACCEPTED = "accepted"
_PICKED_UP = "picked_up"
_COMPLETED = "completed"


def _now():
    """Return the current simulated tick."""
    return globalvar.get_value("time", 0)


def _choose_speed():
    """Pick a configured speed that divides the grid cell size.

    Speeds that divide the cell size let a rider land exactly on each street
    intersection, so movement stays aligned with the street grid. Falls back
    to any configured speed if no divisor lies in the configured range.

    Returns:
        Integer speed in units per tick.
    """
    cell = PathPlanner.cell_size()
    low, high = PARAMS["speed_min"], PARAMS["speed_max"]
    candidates = [s for s in range(low, high + 1) if s > 0 and cell % s == 0]
    if not candidates:
        candidates = list(range(low, high + 1))
    return random.choice(candidates)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position (always on a street).
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Orders currently assigned to this rider.
        special_case: True while the rider is stopped at a merchant or
            customer location.
        target: Current destination (x, y) or None when idle.
        delivered_count: Number of orders completed by this rider.
        log: List of status-change dicts with keys "event" and "order_id".
    """

    def __init__(self, rider_id):
        """Create a rider on a street intersection with a valid speed.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = PathPlanner.random_road_point()
        self.speed = _choose_speed()
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.target = None
        self.delivered_count = 0
        self.log = []
        self._record(EVENT_SPAWN, None)
        logger.info("Rider %d spawned at (%d, %d) speed %d",
                    self.rider_id, self.x, self.y, self.speed)

    @property
    def position(self):
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def is_available(self):
        """Return True if the rider is idle and holds no orders."""
        return self.state == STATE_IDLE and not self.orders

    def reset_idle(self):
        """Force the rider back to the idle state (used for repairs)."""
        self.state = STATE_IDLE
        self.target = None
        self.special_case = False

    def move(self):
        """Advance the rider by one simulation tick.

        Handles order acceptance, state transitions, movement along the
        street grid and arrival events at merchants and customers.
        """
        now = _now()
        self.special_case = False
        self._accept_new_orders(now)
        self._refresh_target()
        if self.target is None:
            return
        self._travel()
        if self.position == self.target:
            self._handle_arrival(now)
            self._refresh_target()

    def _accept_new_orders(self, now):
        """Accept orders newly added to this rider's list."""
        for order in self.orders:
            if order.status in (_PENDING, _ASSIGNED):
                order.mark_accepted(now)
                self._record(EVENT_ACCEPTED, order.id)

    def _refresh_target(self):
        """Derive the state and destination from the current order list.

        Pickups take priority: while any accepted order awaits pickup the
        rider is picking up; otherwise, if picked-up orders exist, it is
        delivering to the nearest customer; otherwise it is idle.
        """
        picking = [o for o in self.orders if o.status == _ACCEPTED]
        delivering = [o for o in self.orders if o.status == _PICKED_UP]
        if picking:
            self.state = STATE_PICKING_UP
            self.target = min((o.res_pos for o in picking),
                              key=lambda p: manhattan(self.position, p))
        elif delivering:
            self.state = STATE_DELIVERING
            self.target = min((o.cus_pos for o in delivering),
                              key=lambda p: manhattan(self.position, p))
        else:
            self.state = STATE_IDLE
            self.target = None

    def _travel(self):
        """Move along streets toward the target using the speed budget."""
        remaining = self.speed
        while remaining > 0 and self.position != self.target:
            new_pos, used = PathPlanner.step_towards(
                self.position, self.target, remaining)
            if used == 0:
                break
            self.x, self.y = new_pos
            remaining -= used

    def _handle_arrival(self, now):
        """Process pickup or delivery events at the current location."""
        self.special_case = True
        here = self.position
        if self.state == STATE_PICKING_UP:
            for order in self.orders:
                if order.status == _ACCEPTED and order.res_pos == here:
                    order.mark_picked_up(now)
                    self._record(EVENT_ARRIVED_MERCHANT, order.id)
        elif self.state == STATE_DELIVERING:
            done = [o for o in self.orders
                    if o.status == _PICKED_UP and o.cus_pos == here]
            for order in done:
                order.mark_completed(now)
                self._record(EVENT_DELIVERED, order.id)
                self.delivered_count += 1
            if done:
                self.orders[:] = [o for o in self.orders
                                  if o.status != _COMPLETED]

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        self.log.append({
            "time": _now(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def snapshot(self):
        """Return a JSON-serialisable description of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "delivered_count": self.delivered_count,
            "log": list(self.log),
        }

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={self.state_name}, orders={len(self.orders)})")
