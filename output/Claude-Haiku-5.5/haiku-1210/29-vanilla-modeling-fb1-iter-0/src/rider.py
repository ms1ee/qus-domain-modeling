"""Rider model: state machine, street-based movement and event logging.

Rider states:
    0 (IDLE): available for new orders.
    1 (PICKING_UP): en route to the restaurant of the current order.
    2 (DELIVERING): en route to the customer of the current order.

Events written to ``Rider.log``:
    spawn, accepted_order, arrived_at_merchant, delivered_to_customer
"""

import logging
from typing import Any, Dict, List, Optional

import globalvar
from path_planner import PathPlanner, Point, is_street_point

LOGGER = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

INITIAL_X = 435
INITIAL_Y = 385
DEFAULT_SPEED = 10


def _current_time() -> int:
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("simulated_time", 0))


class Rider:
    """A delivery rider that moves on the grid and serves assigned orders.

    On creation the rider registers itself in the global ``riders`` list.
    Any earlier entry with the same ``rider_id`` is replaced, so ID lookups
    always reach the most recently created rider.

    Attributes:
        rider_id: Unique integer identifier.
        x, y: Current integer coordinates.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: Flag for special states (False when on a road).
        log: Chronological list of event dictionaries.
        path: Remaining waypoints of the current route.
        target: Current destination point (restaurant or customer).
        distance_travelled: Total distance moved in map units.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the initial road position and register it.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id = int(rider_id)
        self.x = INITIAL_X
        self.y = INITIAL_Y
        self.speed = int(globalvar.get_value("rider_speed", DEFAULT_SPEED))
        self.state = IDLE
        self.orders: List[Any] = []
        self.log: List[Dict[str, Any]] = []
        self.path: List[Point] = []
        self.target: Optional[Point] = None
        self.distance_travelled = 0
        # Riders are initialised on a road, so no special state applies yet.
        self.special_case = False

        registry = globalvar.get_value("riders")
        if registry is None:
            registry = []
            globalvar.set_value("riders", registry)
        registry[:] = [r for r in registry if r.rider_id != self.rider_id]
        registry.append(self)

        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Return the current position as ``(x, y)``."""
        return self.x, self.y

    def is_idle(self) -> bool:
        """Return True if the rider has no state activity and no orders."""
        return self.state == IDLE and not self.orders

    def state_name(self) -> str:
        """Return a human-readable name for the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def move(self) -> None:
        """Advance the rider by one tick.

        Performs state transitions and writes log entries:
            * Idle with orders -> picking up (``accepted_order``).
            * Picking up, arrived at restaurant -> delivering
              (``arrived_at_merchant``).
            * Delivering, arrived at customer -> completed order
              (``delivered_to_customer``); next order starts pickup or the
              rider returns to idle.
        """
        if not self.orders:
            if self.state != IDLE:
                self._reset_to_idle()
            return

        if self.state == IDLE:
            self._start_pickup()

        if self.state == PICKING_UP:
            if self._advance():
                order = self.orders[0]
                self._record("arrived_at_merchant", order.id)
                self.state = DELIVERING
                self._head_to(order.cus_pos)
        elif self.state == DELIVERING:
            if self._advance():
                self._complete_current_order()

    def _start_pickup(self) -> None:
        """Enter the picking-up state for the first assigned order."""
        order = self.orders[0]
        self.state = PICKING_UP
        self._record("accepted_order", order.id)
        self._head_to(order.res_pos)

    def _complete_current_order(self) -> None:
        """Finish the active order, release resources and advance the queue."""
        order = self.orders.pop(0)
        order.complete(_current_time())
        self._record("delivered_to_customer", order.id)
        self.path = []
        self.target = None
        if self.orders:
            self._start_pickup()
        else:
            self._reset_to_idle()

    def _reset_to_idle(self) -> None:
        """Set the rider to idle and clear any route information."""
        self.state = IDLE
        self.path = []
        self.target = None
        self.special_case = not is_street_point(self.x, self.y)

    def _head_to(self, target: Point) -> None:
        """Set a new destination and plan the route to it."""
        self.target = (int(target[0]), int(target[1]))
        self.path = PathPlanner.plan(self.position, self.target)
        self.special_case = not is_street_point(self.x, self.y)

    def _advance(self) -> bool:
        """Move up to ``speed`` units along the planned route.

        Returns:
            True if the rider has reached the current destination.
        """
        remaining = self.speed
        while remaining > 0 and self.path:
            tx, ty = self.path[0]
            if self.x != tx:
                step = min(remaining, abs(tx - self.x))
                self.x += step if tx > self.x else -step
            elif self.y != ty:
                step = min(remaining, abs(ty - self.y))
                self.y += step if ty > self.y else -step
            else:
                self.path.pop(0)
                continue
            remaining -= step
            self.distance_travelled += step

        while self.path and self.path[0] == (self.x, self.y):
            self.path.pop(0)

        self.special_case = not is_street_point(self.x, self.y)
        return not self.path

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID or None.
        """
        entry = {
            "time": _current_time(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        LOGGER.debug("Rider %s: %s (order %s)", self.rider_id, event, order_id)
