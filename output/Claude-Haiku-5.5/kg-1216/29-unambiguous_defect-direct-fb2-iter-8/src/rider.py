"""Rider model: state machine, street-constrained movement and event log."""

import logging

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_SPEED = 10
MAX_BLOCKED_TICKS = 2
_PENDING_STATUSES = ("created", "assigned")
_STATUS_FOR_STATE = {
    STATE_PICKING_UP: "picking_up",
    STATE_DELIVERING: "delivering",
}

_planner = PathPlanner()


def _current_tick():
    """Return the current simulated tick."""
    return globalvar.get_value("tick", 0)


def _all_riders():
    """Return the list of riders currently managed by the system."""
    return globalvar.get_value("riders") or []


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current position on the 800x800 map.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Orders assigned to this rider (queued and active).
        current_order: The order being served right now, or None.
        special_case: True while the rider is waiting on a blocked street.
        log: List of dict entries recording every status change.
    """

    def __init__(self, rider_id, speed=None):
        """Create a rider on a free road point and log its spawn.

        Args:
            rider_id: Unique identifier for the rider.
            speed: Optional speed in units per tick; defaults to the
                configured ``rider_speed``.
        """
        if speed is None:
            config = globalvar.get_value("config") or {}
            speed = config.get("rider_speed", DEFAULT_SPEED)
        self.rider_id = rider_id
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.current_order = None
        self.special_case = False
        self.path = []
        self.blocked_ticks = 0
        self.total_distance = 0
        self.log = []
        occupied = {r.position for r in _all_riders() if r is not self}
        self.x, self.y = _planner.spawn_point(rider_id, occupied)
        self._record("spawn", None)

    @property
    def position(self):
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @property
    def state_name(self):
        """Return a human readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug("rider %s: %s order=%s", self.rider_id, event, order_id)

    def _next_assigned(self):
        """Return the first queued order that has not been started yet.

        Orders appended directly to ``orders`` (status "created") and orders
        registered through ``Order.assign_to`` (status "assigned") are both
        accepted.
        """
        return next((o for o in self.orders if o.status in _PENDING_STATUSES), None)

    def _begin_order(self, order):
        """Start serving an order: enter the picking-up state."""
        self.current_order = order
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        if order.rider_id is None:
            order.rider_id = self.rider_id
        self.path = []
        self.blocked_ticks = 0
        self._record("accepted_order", order.id)

    def _arrive_merchant(self, order):
        """Handle arrival at the restaurant: switch to delivering."""
        self._record("arrived_at_merchant", order.id)
        order.status = "delivering"
        self.state = STATE_DELIVERING
        self.path = []
        self.blocked_ticks = 0

    def _deliver(self, order):
        """Handle delivery at the customer: complete and release the rider."""
        self._record("delivered_to_customer", order.id)
        order.complete(_current_tick())
        if order in self.orders:
            self.orders.remove(order)
        self.current_order = None
        self.state = STATE_IDLE
        self.path = []
        self.blocked_ticks = 0

    def _sync_current_order(self):
        """Repair the link between rider state and its current order."""
        if self.state == STATE_IDLE:
            self.current_order = None
            return
        wanted = _STATUS_FOR_STATE[self.state]
        if (self.current_order is not None
                and self.current_order in self.orders
                and self.current_order.status == wanted):
            return
        found = next((o for o in self.orders if o.status == wanted), None)
        self.path = []
        if found is None:
            logger.warning("rider %s lost its order; returning to idle",
                           self.rider_id)
            self.state = STATE_IDLE
            self.current_order = None
            return
        self.current_order = found

    def _occupied_by_other(self, point):
        """Return True when another rider currently stands on ``point``."""
        return any(r is not self and r.position == point for r in _all_riders())

    def _advance(self, target):
        """Move up to ``speed`` unit steps toward ``target`` along streets.

        Deadlock avoidance: a rider blocked by another rider waits for at
        most MAX_BLOCKED_TICKS ticks, then proceeds regardless.
        """
        if not self.path or self.path[-1] != target:
            try:
                self.path = _planner.plan(self.position, target)
            except ValueError as exc:
                logger.warning("rider %s route error: %s; snapping to road",
                               self.rider_id, exc)
                self.x, self.y = _planner.nearest_road_point(self.x, self.y)
                self.path = []
                return
        budget = self.speed
        while budget > 0 and self.path:
            nxt = self.path[0]
            if self._occupied_by_other(nxt):
                self.blocked_ticks += 1
                if self.blocked_ticks <= MAX_BLOCKED_TICKS:
                    self.special_case = True
                    return
                logger.info("rider %s forces passage to break a deadlock",
                            self.rider_id)
            self.blocked_ticks = 0
            self.x, self.y = nxt
            self.path.pop(0)
            self.total_distance += 1
            budget -= 1
        self.special_case = False

    def move(self):
        """Advance the rider by one tick, applying state transitions.

        Transitions take effect in the same tick in which the rider reaches
        the relevant location:
            idle -> picking up when an assigned order is accepted;
            picking up -> delivering on arrival at the restaurant;
            delivering -> idle after the customer is reached and served.
        """
        self._sync_current_order()
        if self.state == STATE_IDLE:
            nxt = self._next_assigned()
            if nxt is None:
                return
            self._begin_order(nxt)
        order = self.current_order
        if order is None:
            return
        if self.state == STATE_PICKING_UP:
            self._advance(order.res_pos)
            if self.position == order.res_pos:
                self._arrive_merchant(order)
        elif self.state == STATE_DELIVERING:
            self._advance(order.cus_pos)
            if self.position == order.cus_pos:
                self._deliver(order)

    def recover(self):
        """Reset transient movement data after an unexpected error."""
        self.path = []
        self.blocked_ticks = 0
        self.special_case = False
        self._sync_current_order()

    def to_dict(self):
        """Return a JSON-serializable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "total_distance": self.total_distance,
            "log": self.log,
        }

    @classmethod
    def from_dict(cls, data, orders_by_id):
        """Rebuild a rider from its saved representation.

        Args:
            data: Dictionary produced by ``to_dict``.
            orders_by_id: Mapping of order id to Order objects.

        Returns:
            The reconstructed Rider.
        """
        rider = cls(int(data["rider_id"]), speed=data.get("speed"))
        rider.x = int(data.get("x", rider.x))
        rider.y = int(data.get("y", rider.y))
        rider.state = int(data.get("state", STATE_IDLE))
        rider.special_case = bool(data.get("special_case", False))
        rider.total_distance = int(data.get("total_distance", 0))
        rider.orders = [orders_by_id[i] for i in data.get("orders", [])
                        if i in orders_by_id]
        rider.log = list(data.get("log", []))
        rider.path = []
        rider.current_order = None
        rider._sync_current_order()
        return rider
