"""Rider model: state machine, route following and order execution."""

import logging

import config
import globalvar
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")


def _now():
    """Return the current simulated tick (0 when unset)."""
    value = globalvar.get_value("tick")
    return value if isinstance(value, int) else 0


class Position(tuple):
    """An immutable (x, y) point that compares equal to any 2-item tuple or list.

    It behaves like a tuple for hashing and indexing, so it can be used in
    sets and dictionaries, and it also compares equal to ``[x, y]``.
    """

    __slots__ = ()

    def __eq__(self, other):
        if isinstance(other, (tuple, list)) and len(other) == 2:
            return self[0] == other[0] and self[1] == other[1]
        return NotImplemented

    def __ne__(self, other):
        result = self.__eq__(other)
        if result is NotImplemented:
            return result
        return not result

    __hash__ = tuple.__hash__


class Rider:
    """A delivery rider that moves on the street grid and executes orders.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current integer coordinates (0-800).
        speed: Distance units travelled per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: Assigned orders; the first element is the active order.
        special_case: True while the rider is yielding to another rider.
        route: Remaining waypoints of the current leg.
        log: Chronological list of status-change dictionaries.
        distance_travelled: Total distance moved so far.
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2
    STATE_NAMES = {0: "idle", 1: "picking up", 2: "delivering"}

    def __init__(self, rider_id, speed=None):
        """Create a rider at the spawn point in the idle state.

        Args:
            rider_id: Unique identifier supplied by the system.
            speed: Optional movement speed in units/tick.
        """
        self.rider_id = rider_id
        spawn_x, spawn_y = config.SPAWN_POINT
        self.x = int(spawn_x)
        self.y = int(spawn_y)
        self.speed = int(speed if speed is not None else config.DEFAULT_SPEED)
        self.state = Rider.IDLE
        self.orders = []
        self.special_case = False
        self.route = []
        self.wait_ticks = 0
        self.distance_travelled = 0
        self.log = []
        self._record("spawn", None)

    @property
    def position(self):
        """Current position as a Position (tuple-compatible, also equal to lists)."""
        return Position((self.x, self.y))

    def current_order(self):
        """Return the active order (first in the list) or None."""
        return self.orders[0] if self.orders else None

    def target(self):
        """Return the current destination: restaurant while picking up, customer while delivering."""
        order = self.current_order()
        if order is None:
            return None
        if self.state == Rider.DELIVERING:
            return order.cus_pos
        return order.res_pos

    def move(self, occupied=None):
        """Advance the rider by one tick and apply state transitions.

        Transitions:
            idle -> picking up when an order is present ("accepted_order").
            The rider starts moving towards the restaurant in the same tick.
            picking up -> delivering on reaching the restaurant
                ("arrived_at_merchant").
            delivering -> idle on reaching the customer
                ("delivered_to_customer").

        Args:
            occupied: Optional set of (x, y) positions held by other riders.
                The rider yields for up to ``config.WAIT_LIMIT`` ticks when
                its next waypoint is occupied, then proceeds to avoid
                deadlock.

        Returns:
            The completed Order when a delivery finishes this tick,
            otherwise None.
        """
        order = self.current_order()
        if order is None:
            if self.state != Rider.IDLE:
                logger.warning("Rider R%s had no orders while state=%s; resetting to idle",
                               self.rider_id, self.state)
                self._reset_to_idle()
            return None

        if self.state == Rider.IDLE:
            self._accept_order(order)

        goal = self.target()
        if self.position == goal and not self.route:
            if self.state == Rider.PICKING_UP:
                self._arrive_at_merchant(order)
                return None
            return self._deliver(order)

        if not self.route:
            self.route = PathPlanner.plan(self.position, goal)
        self._advance(occupied)
        return None

    def _accept_order(self, order):
        """Transition from idle to picking up."""
        self.state = Rider.PICKING_UP
        self.route = []
        self.wait_ticks = 0
        order.status = "picking_up"
        self._record("accepted_order", order.id)

    def _arrive_at_merchant(self, order):
        """Transition from picking up to delivering at the restaurant."""
        self._record("arrived_at_merchant", order.id)
        self.state = Rider.DELIVERING
        self.route = []
        self.wait_ticks = 0
        order.status = "delivering"

    def _deliver(self, order):
        """Finish the active order and return the rider to idle."""
        self._record("delivered_to_customer", order.id)
        if self.orders and self.orders[0] is order:
            self.orders.pop(0)
        else:
            self.orders.remove(order)
        order.complete(_now())
        self._reset_to_idle()
        return order

    def _reset_to_idle(self):
        """Set the rider to the idle state and clear transient data."""
        self.state = Rider.IDLE
        self.route = []
        self.special_case = False
        self.wait_ticks = 0

    def _advance(self, occupied):
        """Move along the current route by up to ``speed`` units.

        Waypoints are axis-aligned, so movement is straight horizontal or
        vertical. Yields to other riders occupying the next waypoint.
        """
        if not self.route:
            return
        next_point = self.route[0]
        if occupied and next_point in occupied and self.wait_ticks < config.WAIT_LIMIT:
            self.wait_ticks += 1
            self.special_case = True
            return
        self.wait_ticks = 0
        self.special_case = False

        remaining = self.speed
        while remaining > 0 and self.route:
            tx, ty = self.route[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist <= remaining:
                self.x, self.y = tx, ty
                self.distance_travelled += dist
                remaining -= dist
                self.route.pop(0)
            else:
                if dx != 0:
                    step = min(remaining, abs(dx))
                    self.x += step if dx > 0 else -step
                else:
                    step = min(remaining, abs(dy))
                    self.y += step if dy > 0 else -step
                self.distance_travelled += step
                remaining = 0

    def _record(self, event, order_id):
        """Append a status-change entry to the rider log."""
        entry = {
            "event": event,
            "order_id": order_id,
            "time": _now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.info("Rider R%s %s order=%s t=%s pos=(%s,%s)",
                    self.rider_id, event, order_id, entry["time"], self.x, self.y)

    def to_dict(self):
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": Rider.STATE_NAMES.get(self.state, "unknown"),
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "distance_travelled": self.distance_travelled,
            "log": list(self.log),
        }
