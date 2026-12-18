"""Rider entity: state machine, movement along streets and event logging.

State transitions:
    IDLE (0) -> PICKING_UP (1) when an order is assigned.
    PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant.
    DELIVERING (2) -> IDLE (0) on delivery (or -> PICKING_UP for the next order).
"""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

HUB_POSITION = (400, 400)   # street intersection where new riders start
DEFAULT_SPEED = 50          # units per tick
DEFAULT_WAGE = 20
DEFAULT_MAX_WAIT = 2


class Rider:
    """A delivery rider that moves on the grid and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current integer coordinates.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders (the first one is the active order).
        special_case: True while the rider is waiting to avoid a conflict.
        route: Remaining waypoints to the current target.
        log: Status change records (dicts with "event" and "order_id").
    """

    def __init__(self, rider_id, speed=None, position=HUB_POSITION):
        """Create a rider and log its spawn event.

        Args:
            rider_id: Unique identifier.
            speed: Optional speed override (units per tick).
            position: Optional starting (x, y); defaults to the hub.
        """
        self.rider_id = int(rider_id)
        self.x = int(position[0])
        self.y = int(position[1])
        if speed is None:
            speed = globalvar.get_config("rider_speed", DEFAULT_SPEED)
        self.speed = int(speed)
        self.state = IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.log = []
        self.distance_travelled = 0
        self.completed_count = 0
        self._accepted_ids = set()
        self._wait_ticks = 0
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Properties and helpers
    # ------------------------------------------------------------------ #
    @property
    def pos(self):
        """Return the current position as an (x, y) tuple."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Return the human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    @staticmethod
    def _now():
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0) or 0)

    def _record(self, event, order_id):
        """Append a status change entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order identifier or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("rider=%d t=%d event=%s order=%s pos=(%d,%d)",
                    self.rider_id, entry["time"], event, order_id, self.x, self.y)

    # ------------------------------------------------------------------ #
    # Simulation step
    # ------------------------------------------------------------------ #
    def move(self, advance_clock=True):
        """Advance the rider by one tick.

        Accepts newly appended orders, moves along the planned route using at
        most ``speed`` units and processes arrivals at the restaurant or the
        customer.

        Args:
            advance_clock: When True (default) this call advances the global
                simulated time by one tick. SystemManager advances the clock
                itself and passes False so that riders do not double-count.
        """
        if advance_clock:
            globalvar.set_value("tick", self._now() + 1)
        self._accept_new_orders()
        if self.state == IDLE:
            return
        if self.route:
            self._travel()
        while not self.route and self.state != IDLE:
            self._handle_arrival()

    def _accept_new_orders(self):
        """Detect orders appended to ``orders`` and start pickup when idle."""
        for order in self.orders:
            if order.id in self._accepted_ids:
                continue
            self._accepted_ids.add(order.id)
            self._record("accepted_order", order.id)
            if self.state == IDLE:
                self._begin_pickup(order)

    def _begin_pickup(self, order):
        """Switch to the picking-up state and plan the route to the restaurant.

        Args:
            order: Order to pick up next.
        """
        self.state = PICKING_UP
        self.special_case = False
        self._wait_ticks = 0
        order.status = "picking_up"
        self.route = PathPlanner.plan(self.pos, order.res_pos)

    def _travel(self):
        """Move along the route using the tick's movement budget.

        Movement is axis-aligned. If the next step would land on a moving
        rider, the rider waits (special_case=True). After ``max_wait_ticks``
        waits it proceeds anyway to avoid deadlocks.
        """
        budget = self.speed
        max_wait = int(globalvar.get_config("max_wait_ticks", DEFAULT_MAX_WAIT))
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            dx, dy = tx - self.x, ty - self.y
            if dx == 0 and dy == 0:
                self.route.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                nx, ny = self.x + (step if dx > 0 else -step), self.y
            else:
                step = min(budget, abs(dy))
                nx, ny = self.x, self.y + (step if dy > 0 else -step)
            if self._is_occupied(nx, ny):
                self.special_case = True
                if self._wait_ticks < max_wait:
                    self._wait_ticks += 1
                    return
                logger.warning("rider=%d forced to proceed to avoid deadlock",
                               self.rider_id)
            self._wait_ticks = 0
            self.special_case = False
            self.x, self.y = nx, ny
            self.distance_travelled += step
            budget -= step
            if (self.x, self.y) == (tx, ty):
                self.route.pop(0)

    def _is_occupied(self, x, y):
        """Return True if another active (non-idle) rider stands at (x, y)."""
        for other in globalvar.get_value("riders") or []:
            if other is self or other.state == IDLE:
                continue
            if other.x == x and other.y == y:
                return True
        return False

    def _handle_arrival(self):
        """Process arrival at the current target (restaurant or customer)."""
        now = self._now()
        if self.state == PICKING_UP:
            order = self.orders[0]
            order.mark_picked_up(now)
            self._record("arrived_at_merchant", order.id)
            self.state = DELIVERING
            order.status = "delivering"
            self.route = PathPlanner.plan(self.pos, order.cus_pos)
        elif self.state == DELIVERING:
            order = self.orders.pop(0)
            order.complete(now)
            self._record("delivered_to_customer", order.id)
            self.completed_count += 1
            self._accepted_ids.discard(order.id)
            wage = int(globalvar.get_config("rider_wage", DEFAULT_WAGE))
            globalvar.add_funds(-wage)
            if self.orders:
                self._begin_pickup(self.orders[0])
            else:
                self.state = IDLE
                self.route = []
                self.special_case = False
        else:
            self.route = []

    def repair_state(self):
        """Restore a consistent state after an unexpected error.

        Removes completed orders and fixes the state/route combination.
        """
        self.orders = [o for o in self.orders if o.status != "completed"]
        if not self.orders:
            self.state = IDLE
            self.route = []
            self.special_case = False
        elif self.state == IDLE:
            self._begin_pickup(self.orders[0])
        elif not self.route:
            target = (self.orders[0].res_pos if self.state == PICKING_UP
                      else self.orders[0].cus_pos)
            self.route = PathPlanner.plan(self.pos, target)

    # ------------------------------------------------------------------ #
    # Persistence
    # ------------------------------------------------------------------ #
    def to_dict(self):
        """Serialise the rider to a JSON-compatible dictionary."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "order_ids": [o.id for o in self.orders],
            "special_case": self.special_case,
            "route": [list(p) for p in self.route],
            "log": [dict(e) for e in self.log],
            "accepted_ids": sorted(self._accepted_ids),
            "wait_ticks": self._wait_ticks,
            "distance_travelled": self.distance_travelled,
            "completed_count": self.completed_count,
        }

    @classmethod
    def from_dict(cls, data, orders_by_id):
        """Rebuild a rider from :meth:`to_dict` output.

        Args:
            data: Dictionary produced by :meth:`to_dict`.
            orders_by_id: Mapping of order ID to Order objects.

        Returns:
            Restored Rider instance.
        """
        rider = cls.__new__(cls)
        rider.rider_id = int(data["rider_id"])
        rider.x = int(data["x"])
        rider.y = int(data["y"])
        rider.speed = int(data["speed"])
        rider.state = int(data["state"])
        rider.orders = [orders_by_id[i] for i in data.get("order_ids", [])
                        if i in orders_by_id]
        rider.special_case = bool(data.get("special_case", False))
        rider.route = [tuple(p) for p in data.get("route", [])]
        rider.log = list(data.get("log", []))
        rider.distance_travelled = int(data.get("distance_travelled", 0))
        rider.completed_count = int(data.get("completed_count", 0))
        rider._accepted_ids = set(data.get("accepted_ids", []))
        rider._wait_ticks = int(data.get("wait_ticks", 0))
        return rider
