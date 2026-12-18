"""Rider model: state machine, street-based movement and route legs."""

import logging
import math
from collections import deque

import globalvar
from grid_map import GridMap, manhattan
from order_model import STATUS_COMPLETED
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

# Reasonable movement speed in units per tick (a 100-unit block takes 10 ticks).
RIDER_SPEED = 10

EVENT_SPAWN = "spawn"
EVENT_ACCEPTED = "accepted_order"
EVENT_ARRIVED_MERCHANT = "arrived_at_merchant"
EVENT_DELIVERED = "delivered_to_customer"

PICKUP = "pickup"
DROPOFF = "dropoff"


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Each assigned order is expanded into route *legs*: a leg is a tuple
    ``(node, stop)`` where ``node`` is the next point to reach and ``stop``
    is ``None`` or a ``(kind, order)`` pair marking a pickup or dropoff that
    happens on arrival at that node.
    """

    def __init__(self, rider_id):
        """Create a rider placed in the centre of a grid cell.

        The cell centre is a road-side location that is neither a restaurant
        or customer point (integer hundreds) nor a street line. Riders drive
        from there onto the nearest street when they receive their first leg.

        Args:
            rider_id: Unique integer identifier assigned by the system.
        """
        grid = GridMap()
        self.rider_id = int(rider_id)
        col = (self.rider_id * 5) % grid.grid_dimension
        row = (self.rider_id * 3) % grid.grid_dimension
        self.x = col * grid.cell_size + grid.cell_size // 2
        self.y = row * grid.cell_size + grid.cell_size // 2
        self.speed = RIDER_SPEED
        self.state = STATE_IDLE
        self.orders = []
        self.special_case = False
        self.log = []
        self._grid = grid
        self._planner = PathPlanner(grid)
        self._legs = deque()
        self._planned_ids = set()
        self._record(EVENT_SPAWN, None)

    def __repr__(self):
        return (f"Rider(id={self.rider_id}, pos=({self.x}, {self.y}), "
                f"state={self.state}, orders={len(self.orders)})")

    @property
    def position(self):
        """Current (x, y) position as a tuple."""
        return (self.x, self.y)

    @position.setter
    def position(self, value):
        self.x, self.y = int(value[0]), int(value[1])

    @property
    def location(self):
        """Alias of ``position``."""
        return self.position

    @location.setter
    def location(self, value):
        self.position = value

    @property
    def pos(self):
        """Alias of ``position``."""
        return self.position

    @pos.setter
    def pos(self, value):
        self.position = value

    def _current_tick(self):
        return int(globalvar.get_value("current_tick", 0))

    def _record(self, event, order_id):
        """Append a status log entry for the current moment."""
        self.log.append({
            "time": self._current_tick(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    def is_idle(self):
        """Return True when the rider is available for new orders."""
        return self.state == STATE_IDLE and not self.orders

    def planning_position(self):
        """Return the point where the next planned leg starts.

        Used for distance estimates when choosing a rider for a new order.
        """
        if self._legs:
            return self._legs[-1][0]
        return (self.x, self.y)

    def route_points(self):
        """Return the current position followed by all planned route nodes."""
        return [(self.x, self.y)] + [node for node, _ in self._legs]

    def estimate_ticks(self):
        """Estimate the number of ticks needed to finish all planned legs."""
        total = 0
        previous = (self.x, self.y)
        for node, _ in self._legs:
            total += manhattan(previous, node)
            previous = node
        if total == 0:
            return 0
        return math.ceil(total / self.speed)

    def plan_pending_orders(self):
        """Create route legs for orders that have been assigned but not planned.

        Each new order is accepted by logging an ``accepted_order`` event,
        and its pickup and dropoff stops are appended to the route queue.
        """
        for order in self.orders:
            if order.id in self._planned_ids:
                continue
            self._planned_ids.add(order.id)
            start = self.planning_position()
            to_restaurant = self._planner.plan_from(start, order.res_pos)
            to_customer = self._planner.plan(order.res_pos, order.cus_pos)
            order.distance = PathPlanner.path_length(to_customer)
            self._append_path(to_restaurant, (PICKUP, order))
            self._append_path(to_customer, (DROPOFF, order))
            self._record(EVENT_ACCEPTED, order.id)
            logger.debug("rider %s accepted order %s", self.rider_id, order.id)
        self._refresh_state()

    def _append_path(self, path, stop):
        """Append the points of ``path`` (excluding its first) as legs."""
        for node in path[1:-1]:
            self._legs.append((node, None))
        self._legs.append((path[-1], stop))

    def _refresh_state(self):
        """Derive the rider state from the next stop in the route queue."""
        new_state = STATE_IDLE
        for _, stop in self._legs:
            if stop is not None:
                kind = stop[0]
                new_state = STATE_PICKING_UP if kind == PICKUP else STATE_DELIVERING
                break
        self.state = new_state

    def move(self):
        """Advance the rider by one simulation tick.

        Handles order acceptance, movement toward the next point, arrival at
        the restaurant (idle/picking up -> delivering) and delivery to the
        customer (delivering -> idle when no further orders remain).
        """
        self.plan_pending_orders()
        if not self._legs:
            self.special_case = False
            self._refresh_state()
            return

        target, stop = self._legs[0]
        self._step_towards(target)
        if (self.x, self.y) == target:
            self._legs.popleft()
            if stop is not None:
                self._handle_stop(stop)
        self._refresh_state()

    def _step_towards(self, target):
        """Move up to ``speed`` units along the street toward ``target``."""
        tx, ty = target
        dx = tx - self.x
        dy = ty - self.y
        if dx != 0:
            step = min(self.speed, abs(dx))
            self.x += step if dx > 0 else -step
        elif dy != 0:
            step = min(self.speed, abs(dy))
            self.y += step if dy > 0 else -step
        alignment = self._planner.alignment((self.x, self.y), target)
        self.special_case = alignment in ("above", "below")

    def _handle_stop(self, stop):
        """Process arrival at a pickup or dropoff location."""
        kind, order = stop
        tick = self._current_tick()
        if kind == PICKUP:
            order.mark_picked_up(tick)
            self._record(EVENT_ARRIVED_MERCHANT, order.id)
        else:
            order.complete(tick)
            if order in self.orders:
                self.orders.remove(order)
            self._record(EVENT_DELIVERED, order.id)
            logger.info("order %s delivered by rider %s", order.id, self.rider_id)

    def reset_route(self):
        """Recover from an inconsistent state.

        Drops completed orders and clears the route so that pending orders
        are planned again from the rider's current position.
        """
        self._legs.clear()
        self._planned_ids.clear()
        self.orders = [o for o in self.orders if o.status != STATUS_COMPLETED]
        self.special_case = False
        self._refresh_state()

    def to_dict(self):
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES.get(self.state, "unknown"),
            "orders": [o.id for o in self.orders],
            "special_case": self.special_case,
            "log": list(self.log),
        }
