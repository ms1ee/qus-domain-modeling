"""Rider model: state machine, movement and event logging.

Rider states:
    0 (idle)        -- available for new orders
    1 (picking up)  -- driving to the restaurant
    2 (delivering)  -- driving to the customer

Orders are queued in ``rider.orders``; the first element is the active
order. Appending an order to ``rider.orders`` is enough to assign it; the
state transition and its log entry happen inside ``move()``.
"""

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

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"


class Rider:
    """A delivery rider that moves on the grid and carries orders.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate (0-800).
        y: Current y coordinate (0-800).
        speed: Movement in units per tick.
        state: Integer state enum (0 idle, 1 picking up, 2 delivering).
        orders: Queue of assigned orders (first is active).
        special_case: True when the rider is directly above/below its target
            (straight-line movement).
        path: Remaining waypoints for the current leg.
        log: List of event dictionaries (keys include "event" and "order_id").
    """

    def __init__(self, rider_id, x=None, y=None, speed=None, state=STATE_IDLE):
        """Create a rider and log its spawn event.

        Args:
            rider_id: Unique integer identifier.
            x: Optional start x; defaults to the configured start position.
            y: Optional start y; defaults to the configured start position.
            speed: Optional speed in units/tick; defaults to configuration.
            state: Initial state (defaults to idle).

        Raises:
            ValueError: If the speed is not positive.
        """
        if x is None or y is None:
            x, y = config.RIDER_START_POSITION
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed if speed is not None else config.DEFAULT_RIDER_SPEED)
        if self.speed <= 0:
            raise ValueError("Rider speed must be a positive integer")
        self.state = int(state)
        self.orders = []
        self.special_case = False
        self.path = []
        self.log = []
        self._record_event(EVENT_SPAWN, None)

    @property
    def position(self):
        """Return the current position as a tuple ``(x, y)``."""
        return (self.x, self.y)

    @property
    def current_order(self):
        """Return the active order, or None when the queue is empty."""
        return self.orders[0] if self.orders else None

    @property
    def state_name(self):
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self):
        """Advance the rider by one tick.

        Handles idle-to-picking-up transitions when orders are queued,
        movement along the planned path, arrival at the restaurant
        (picking up to delivering) and delivery completion (delivering to
        idle). Any unexpected exception is logged and the rider is recovered
        to a consistent state.
        """
        tick = self._now()
        try:
            if not self.orders:
                if self.state != STATE_IDLE or self.path:
                    self._return_to_idle()
                return
            order = self.orders[0]
            if self.state == STATE_IDLE:
                self._accept_order(order, tick)
            self._travel()
            self._record_position(order)
            if not self.path:
                if self.state == STATE_PICKING_UP:
                    self._arrive_at_merchant(order, tick)
                elif self.state == STATE_DELIVERING:
                    self._deliver(order, tick)
        except Exception:
            logger.exception("Rider %s failed during move; recovering", self.rider_id)
            self._recover()

    def _now(self):
        """Return the current simulated tick."""
        return globalvar.get_value("tick", 0)

    def _accept_order(self, order, tick):
        """Transition idle to picking up and plan the route to the restaurant."""
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        order.rider_id = self.rider_id
        order.accepted_time = tick
        self._plan_to(order.res_center)
        self._record_position(order)
        self._record_event(EVENT_ACCEPTED, order.id, tick)
        logger.info("Rider %s accepted order %s", self.rider_id, order.id)

    def _arrive_at_merchant(self, order, tick):
        """Transition picking up to delivering and plan the route to the customer."""
        self.state = STATE_DELIVERING
        order.status = "delivering"
        order.picked_up_time = tick
        self._plan_to(order.cus_center)
        self._record_event(EVENT_ARRIVED_MERCHANT, order.id, tick)
        logger.info("Rider %s arrived at merchant for order %s", self.rider_id, order.id)

    def _deliver(self, order, tick):
        """Complete the active order, release the rider and credit funds."""
        order.complete(tick)
        funds = globalvar.get_value("funds", 0)
        globalvar.set_value("funds", funds + config.DELIVERY_FEE)
        history = globalvar.get_value("order_history", [])
        history.append(order)
        self.orders.remove(order)
        self._return_to_idle()
        self._record_event(EVENT_DELIVERED, order.id, tick)
        logger.info("Rider %s delivered order %s", self.rider_id, order.id)

    def _plan_to(self, target):
        """Plan a path from the current position to ``target``.

        Other riders' positions are passed to the planner to reduce
        path conflicts. ``special_case`` is set when the target is directly
        above or below (same x) or beside (same y) the rider.
        """
        riders = globalvar.get_value("riders", []) or []
        occupied = {r.position for r in riders if r is not self}
        planner = PathPlanner(occupied)
        self.path = planner.plan(self.position, target)
        self.special_case = (self.x == target[0] or self.y == target[1]) \
            and self.position != tuple(target)

    def _travel(self):
        """Spend this tick's movement budget along the planned waypoints."""
        budget = self.speed
        while budget > 0 and self.path:
            target = self.path[0]
            current = self.position
            if current == target:
                self.path.pop(0)
                continue
            (self.x, self.y), budget = PathPlanner.step_towards(current, target, budget)
            if self.position == target:
                self.path.pop(0)

    def _record_position(self, order):
        """Append the current position to the order's route if it changed."""
        pos = self.position
        if not order.route or order.route[-1] != pos:
            order.route.append(pos)

    def _return_to_idle(self):
        """Reset movement state to idle."""
        self.state = STATE_IDLE
        self.path = []
        self.special_case = False

    def _recover(self):
        """Restore a consistent state after an unexpected error.

        The path is cleared and the rider returns to idle. If orders are
        still queued they will be re-accepted on the next tick.
        """
        self.path = []
        self.special_case = False
        self.state = STATE_IDLE
        if self.orders:
            self.orders[0].status = "assigned"

    def _record_event(self, event, order_id, tick=None):
        """Append an event entry to ``self.log``.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID, or None.
            tick: Optional tick override; defaults to the current tick.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": self._now() if tick is None else tick,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)

    def to_dict(self):
        """Serialise the rider to a JSON-compatible dictionary.

        Returns:
            Dictionary describing this rider.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "path": [list(point) for point in self.path],
            "log": self.log,
        }

    @classmethod
    def from_dict(cls, data, orders_by_id):
        """Rebuild a rider from ``to_dict`` output.

        Args:
            data: Dictionary produced by ``to_dict``.
            orders_by_id: Mapping of order ID to Order instance.

        Returns:
            A restored Rider instance.
        """
        rider = cls(data["rider_id"], data.get("x"), data.get("y"),
                    data.get("speed"), data.get("state", STATE_IDLE))
        rider.special_case = bool(data.get("special_case", False))
        rider.path = [tuple(point) for point in data.get("path", [])]
        rider.orders = [orders_by_id[i] for i in data.get("order_ids", [])
                        if i in orders_by_id]
        rider.log = list(data.get("log", []))
        return rider

    def __repr__(self):
        """Return a short debugging representation."""
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={self.state_name})")
