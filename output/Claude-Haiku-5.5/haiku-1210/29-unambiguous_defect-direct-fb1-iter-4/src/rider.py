"""Rider entity: state machine, route following and event logging."""

import logging
import random

import globalvar
from path_planner import PathPlanner, is_road

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

MIN_SPEED = 60
MAX_SPEED = 100
STUCK_LIMIT = 3

_PLANNER = PathPlanner()


def _now():
    """Return the current simulated tick."""
    return globalvar.get_value("time", 0)


class Rider:
    """A delivery rider that moves on the street grid and serves orders.

    Orders are appended to ``orders``. The first element is the active order.
    Completed orders are removed from ``orders`` and kept in
    ``completed_orders``.

    State transitions:
        IDLE -> PICKING_UP when the first pending order is accepted.
        PICKING_UP -> DELIVERING on arrival at the restaurant.
        DELIVERING -> IDLE (or PICKING_UP for the next queued order) on
        delivery to the customer.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position on the map.
        speed: Movement in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Pending/active assigned orders (active order first).
        completed_orders: Orders delivered by this rider.
        special_case: True while off the street network or stalled.
        log: List of event dicts with keys "event" and "order_id" (plus
            time, rider_id, x, y and state).
    """

    def __init__(self, rider_id):
        """Create a rider at a random free street position.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = int(rider_id)
        self.speed = random.randint(MIN_SPEED, MAX_SPEED)
        self.state = STATE_IDLE
        self.orders = []
        self.completed_orders = []
        self.special_case = False
        self.log = []
        self.distance_travelled = 0
        self._planner = _PLANNER
        self._path = []
        self._path_index = 0
        self._target = None
        self._wait_ticks = 0
        self.x, self.y = self._planner.random_road_point(self._occupied())
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Properties and helpers
    # ------------------------------------------------------------------
    @property
    def position(self):
        """Return the current position as ``(x, y)``."""
        return (self.x, self.y)

    @property
    def current_order(self):
        """Return the active order or None when the rider has no pending orders."""
        self._drop_completed()
        return self.orders[0] if self.orders else None

    @property
    def state_name(self):
        """Return a human readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def _drop_completed(self):
        """Remove completed orders from the active list."""
        while self.orders and getattr(self.orders[0], "status", None) == "completed":
            done = self.orders.pop(0)
            if done not in self.completed_orders:
                self.completed_orders.append(done)

    def _other_riders(self):
        """Return all riders in the global list except this one."""
        riders = globalvar.get_value("riders") or []
        return [r for r in riders if r is not self]

    def _occupied(self):
        """Return the set of positions currently held by other riders."""
        return {(r.x, r.y) for r in self._other_riders()}

    def _record(self, event, order_id):
        """Append an event entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": _now(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info(
            "t=%s rider=%d event=%s order=%s pos=(%d,%d)",
            entry["time"], self.rider_id, event, order_id, self.x, self.y,
        )

    def _set_state(self, state):
        """Change the state after validating it."""
        if state not in STATE_NAMES:
            raise ValueError(f"Invalid rider state: {state}")
        self.state = state

    def _path_finished(self):
        """Return True when the current route has been fully traversed."""
        return self._path_index >= len(self._path)

    def _plan_to(self, target):
        """Compute a fresh route from the current position to ``target``."""
        self._target = tuple(target)
        self._path = self._planner.plan(self.position, self._target, self._occupied())
        self._path_index = 0
        self._wait_ticks = 0

    def _replan(self):
        """Recompute the route avoiding other riders (deadlock avoidance)."""
        if self._target is None:
            return
        self._path = self._planner.plan(self.position, self._target, self._occupied())
        self._path_index = 0
        self._wait_ticks = 0

    def _step_to(self, point):
        """Move one unit to ``point`` along the current route."""
        self.distance_travelled += abs(point[0] - self.x) + abs(point[1] - self.y)
        self.x, self.y = point
        self._path_index += 1

    # ------------------------------------------------------------------
    # State transitions
    # ------------------------------------------------------------------
    def _accept(self, order):
        """Accept the order: IDLE -> PICKING_UP and head to the restaurant."""
        self._set_state(STATE_PICKING_UP)
        order.mark_picking_up(_now())
        self._record("accepted_order", order.id)
        self._plan_to(order.res_pos)

    def _handle_arrival(self, order):
        """Process the end of the current route according to the state."""
        if self.state == STATE_PICKING_UP:
            order.mark_delivering(_now())
            self._set_state(STATE_DELIVERING)
            self._record("arrived_at_merchant", order.id)
            self._plan_to(order.cus_pos)
        elif self.state == STATE_DELIVERING:
            order.complete(_now())
            fee = globalvar.get_value("delivery_fee", 0)
            globalvar.set_value("funds", globalvar.get_value("funds", 0) + fee)
            if self.orders and self.orders[0] is order:
                self.orders.pop(0)
            if order not in self.completed_orders:
                self.completed_orders.append(order)
            self._record("delivered_to_customer", order.id)
            self._path = []
            self._path_index = 0
            self._target = None
            self._set_state(STATE_IDLE)
            if self.current_order is not None:
                self._accept(self.current_order)

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def _advance_along_path(self):
        """Move up to ``speed`` units along the route for this tick."""
        occupied = self._occupied()
        budget = self.speed
        while budget > 0 and not self._path_finished():
            nxt = self._path[self._path_index]
            if nxt in occupied:
                if self._wait_ticks < STUCK_LIMIT:
                    self._wait_ticks += 1
                    break
                # Waited too long: replan once; proceed regardless to avoid deadlock.
                self._replan()
                if self._path_finished():
                    break
                nxt = self._path[self._path_index]
            self._wait_ticks = 0
            self._step_to(nxt)
            budget -= 1

    def move(self):
        """Advance the rider by one simulated tick.

        Handles order acceptance, movement along the route, arrival at the
        restaurant and delivery completion, logging each key event.
        """
        order = self.current_order
        if order is None:
            if self.state != STATE_IDLE:
                logger.warning("Rider %d had state %d without orders; resetting",
                               self.rider_id, self.state)
                self._set_state(STATE_IDLE)
            self.special_case = False
            return
        if self.state == STATE_IDLE:
            self._accept(order)
        self._advance_along_path()
        if self._path_finished():
            self._handle_arrival(order)
        self.special_case = (not is_road(self.position)) or self._wait_ticks > 0

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [getattr(o, "id", o) for o in self.orders],
            "completed_orders": [getattr(o, "id", o) for o in self.completed_orders],
            "special_case": self.special_case,
        }
