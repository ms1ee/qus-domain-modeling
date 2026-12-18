"""Rider model: movement, state transitions and event logging.

Rider state machine:
    IDLE (0)        -> PICKING_UP (1)  when a new order is assigned.
    PICKING_UP (1)  -> DELIVERING (2)  on arrival at the restaurant.
    DELIVERING (2)  -> IDLE (0)        on delivery to the customer
                                       (or -> PICKING_UP if more orders wait).

Orders are assigned by appending them to ``Rider.orders``. State transitions
and their log entries happen inside ``move()``.

Every key event is appended to ``Rider.log`` as a dict with the keys
"event" and "order_id". Events: "spawn", "accepted_order",
"arrived_at_merchant", "delivered_to_customer".
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Default start: centre of the map (400, 400) converted to its grid cell
# centre, i.e. cell (4, 4) -> (4 * 100 + 50, 4 * 100 + 50) = (450, 450).
DEFAULT_START_X = 450
DEFAULT_START_Y = 450
DEFAULT_SPEED = 10


def _current_tick() -> int:
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("current_tick", 0))


class Rider:
    """A delivery rider that moves along streets and serves orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position in map units (integers, 0-800).
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the active order.
        special_case: True while moving in a straight line to a target
            that lies directly above/below (same x or y) the rider.
        log: Chronological list of event dicts.
    """

    def __init__(self, rider_id: int, x: int = DEFAULT_START_X,
                 y: int = DEFAULT_START_Y, speed: int = DEFAULT_SPEED) -> None:
        """Create a rider in the idle state and log its spawn event.

        Args:
            rider_id: Unique rider identifier.
            x: Starting x coordinate (defaults to the centre of the map's grid cell).
            y: Starting y coordinate.
            speed: Movement speed in units per tick.
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.log: List[Dict[str, Any]] = []
        self._waypoints: Optional[List[Tuple[int, int]]] = None
        self._planner = PathPlanner()
        self._record("spawn", None)

    # ------------------------------------------------------------------ #
    # Logging helpers
    # ------------------------------------------------------------------ #
    def _record(self, event: str, order_id: Optional[int]) -> None:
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
        logger.debug("Rider %d tick %d event=%s order=%s",
                     self.rider_id, entry["tick"], event, order_id)

    # ------------------------------------------------------------------ #
    # Route handling
    # ------------------------------------------------------------------ #
    def _plan_to(self, target: Tuple[int, int]) -> None:
        """Compute the path from the current position to ``target``."""
        route = self._planner.plan((self.x, self.y), target)
        self._waypoints = list(route.waypoints[1:])
        self.special_case = (self.x == target[0] or self.y == target[1])

    def _start_pickup(self) -> None:
        """Enter the PICKING_UP state and head to the active order's restaurant."""
        order = self.orders[0]
        self.state = PICKING_UP
        order.status = "picking up"
        self._plan_to((order.restaurant_x, order.restaurant_y))
        logger.info("Rider %d picking up order %d", self.rider_id, order.id)

    def planned_route(self) -> List[Tuple[int, int]]:
        """Return the rider's current position followed by the remaining waypoints."""
        points = [(self.x, self.y)]
        if self._waypoints:
            points.extend(self._waypoints)
        return points

    def on_order_assigned(self, order: Any) -> None:
        """Handle a new order being appended to ``self.orders``.

        Records the acceptance event and, if the rider is idle, transitions
        to PICKING_UP and plans the route to the restaurant.
        """
        self._record("accepted_order", order.id)
        if self.state == IDLE and self._waypoints is None:
            self._start_pickup()

    # ------------------------------------------------------------------ #
    # Simulation
    # ------------------------------------------------------------------ #
    def move(self) -> None:
        """Advance the rider by one tick.

        If the rider is idle and has an order in ``self.orders`` (however it
        was added), the rider accepts it: the ``accepted_order`` event is
        logged and the pickup leg is planned. The rider then consumes up to
        ``speed`` units of movement along its planned axis-aligned waypoints.
        Arrivals trigger the state transitions and their log entries.
        """
        if not self.orders:
            self.state = IDLE
            self._waypoints = None
            return
        if self.state == IDLE:
            self._record("accepted_order", self.orders[0].id)
            self._start_pickup()
        elif self._waypoints is None:
            self._start_pickup()

        remaining = self.speed
        moved = 0
        while remaining > 0 and self._waypoints:
            tx, ty = self._waypoints[0]
            dx = tx - self.x
            dy = ty - self.y
            dist = abs(dx) + abs(dy)
            if dist <= remaining:
                self.x, self.y = tx, ty
                self._waypoints.pop(0)
                remaining -= dist
                moved += dist
            else:
                if dx != 0:
                    self.x += remaining if dx > 0 else -remaining
                else:
                    self.y += remaining if dy > 0 else -remaining
                moved += remaining
                remaining = 0

        if moved:
            self.orders[0].distance += moved
        if self._waypoints is not None and not self._waypoints:
            self._on_arrival()

    def _on_arrival(self) -> None:
        """Handle reaching the end of the current leg."""
        order = self.orders[0]
        if self.state == PICKING_UP:
            self._record("arrived_at_merchant", order.id)
            self.state = DELIVERING
            order.status = "delivering"
            self._plan_to((order.customer_x, order.customer_y))
            logger.info("Rider %d arrived at restaurant for order %d",
                        self.rider_id, order.id)
        elif self.state == DELIVERING:
            tick = _current_tick()
            order.complete(tick)
            self._record("delivered_to_customer", order.id)
            self.orders.pop(0)
            fee = int(globalvar.get_value("order_fee", 0))
            globalvar.set_value("funds", int(globalvar.get_value("funds", 0)) + fee)
            self._waypoints = None
            if self.orders:
                self._start_pickup()
            else:
                self.state = IDLE
                self.special_case = False
                logger.info("Rider %d is idle again", self.rider_id)

    # ------------------------------------------------------------------ #
    # Serialisation
    # ------------------------------------------------------------------ #
    def order_ids(self) -> List[int]:
        """Return the IDs of all orders currently assigned to this rider."""
        return [o.id for o in self.orders]

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable representation of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": self.order_ids(),
            "log": list(self.log),
        }
