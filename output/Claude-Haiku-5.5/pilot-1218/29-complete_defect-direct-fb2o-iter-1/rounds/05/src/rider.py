"""Rider model: movement along streets, state machine and event log."""

import logging

import globalvar
from grid import node_index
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

# Default movement speed in units per tick, and the initial position of a
# newly created rider: a street intersection (both coordinates lie on grid
# lines, i.e. multiples of 100), so the rider is idle on the street network.
DEFAULT_SPEED = 10
HUB_POSITION = (200, 200)

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

STOP_PATH = "path"
STOP_MERCHANT = "merchant"
STOP_CUSTOMER = "customer"


def _current_tick():
    """Return the current simulated tick from the global store."""
    return globalvar.get_value("tick", 0)


class Rider:
    """A delivery rider that follows street routes one tick at a time.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current map coordinates (integers, 0-800).
        speed: Movement in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders (appended by the dispatcher).
        special_case: True while the rider approaches its target directly
            above or below (same column, vertical approach).
        route: Pending waypoints as ``(x, y, kind, order)`` tuples.
        log: Chronological list of event dictionaries.
    """

    def __init__(self, rider_id, speed=DEFAULT_SPEED, position=HUB_POSITION):
        """Create an idle rider and log its spawn event.

        Args:
            rider_id: Unique identifier.
            speed: Units moved per tick.
            position: Initial ``(x, y)`` map coordinate.
        """
        self.rider_id = int(rider_id)
        self.x = int(position[0])
        self.y = int(position[1])
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.log = []
        self._planned_ids = set()
        self._planner = PathPlanner()
        self._record(EVENT_SPAWN, None)

    @property
    def position(self):
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    def move(self):
        """Advance the rider by one tick.

        Newly assigned orders are planned first. The rider then moves up to
        ``speed`` units along its route, popping waypoints as they are reached
        and triggering state transitions and log entries on arrival.
        """
        self._absorb_new_orders()
        budget = self.speed
        while self.route:
            tx, ty, kind, order = self.route[0]
            if self.x == tx and self.y == ty:
                self.route.pop(0)
                self._on_waypoint(kind, order)
                continue
            if budget <= 0:
                break
            if self.x != tx:
                step = min(abs(tx - self.x), budget)
                self.x += step if tx > self.x else -step
            else:
                step = min(abs(ty - self.y), budget)
                self.y += step if ty > self.y else -step
            budget -= step
        self.special_case = (
            bool(self.route)
            and self.x == self.route[0][0]
            and self.y != self.route[0][1]
        )
        self._update_state()

    def _occupied_nodes(self):
        """Return grid nodes currently occupied by other riders."""
        nodes = set()
        for other in globalvar.get_value("riders", []) or []:
            if other is not self:
                nodes.add(node_index(other.x, other.y))
        return nodes

    def _absorb_new_orders(self):
        """Plan routes for orders appended to ``self.orders`` but not yet planned."""
        for order in list(self.orders):
            if order.id in self._planned_ids:
                continue
            if self.route:
                start = (self.route[-1][0], self.route[-1][1])
            else:
                start = (self.x, self.y)
            stops = [order.res_pos, order.cus_pos]
            kinds = (STOP_MERCHANT, STOP_CUSTOMER)
            for x, y, index in self._planner.plan_route(
                start, stops, self._occupied_nodes()
            ):
                if index is None:
                    self.route.append((x, y, STOP_PATH, None))
                else:
                    self.route.append((x, y, kinds[index], order))
            self._planned_ids.add(order.id)
            self._update_state()
            self._record(EVENT_ACCEPTED, order.id)

    def _on_waypoint(self, kind, order):
        """Handle arrival at a waypoint that carries a stop type."""
        tick = _current_tick()
        if kind == STOP_MERCHANT and order is not None:
            order.mark_picked_up(tick)
            self._update_state()
            self._record(EVENT_ARRIVED, order.id)
        elif kind == STOP_CUSTOMER and order is not None:
            order.mark_completed(tick)
            if order in self.orders:
                self.orders.remove(order)
            self._planned_ids.discard(order.id)
            self._update_state()
            self._record(EVENT_DELIVERED, order.id)

    def _update_state(self):
        """Derive the rider state from the head of its order list."""
        if not self.orders:
            self.state = STATE_IDLE
        elif self.orders[0].picked_up:
            self.state = STATE_DELIVERING
        else:
            self.state = STATE_PICKING_UP

    def _record(self, event, order_id):
        """Append an event entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "tick": _current_tick(),
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug(
            "Rider %d %s order=%s at (%d,%d)",
            self.rider_id, event, order_id, self.x, self.y,
        )

    def __repr__(self):
        return (
            f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
            f"state={self.state}, orders={len(self.orders)})"
        )
