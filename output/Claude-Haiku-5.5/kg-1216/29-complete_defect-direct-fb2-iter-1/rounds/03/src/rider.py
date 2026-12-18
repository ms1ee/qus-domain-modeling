"""Rider model: state machine, route following, and event logging.

Rider states:
    0 (idle)        - available for new orders
    1 (picking up)  - driving to the restaurant of the current order
    2 (delivering)  - driving to the customer of the current order

Assigned orders are queued in ``rider.orders``; the first element is the
order currently being served. Orders are processed in FIFO order, so a rider
can carry several orders with multi-destination routing.
"""

import logging
from typing import Any, Dict, List, Optional, Set

import globalvar
from path_planner import PathPlanner, Point

logger = logging.getLogger(__name__)

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

# Riders spawn at the grid cell center nearest the map center
# (to_cell_center(400, 400) == (450, 450)) and move 10 units per tick.
DEFAULT_SPEED = 10
DEFAULT_X = 450
DEFAULT_Y = 450


def current_tick() -> int:
    """Return the simulated time from the global store.

    Returns:
        Current tick as an integer.
    """
    return int(globalvar.get_value("tick", 0) or 0)


class Rider:
    """A delivery rider that moves across the grid map.

    Attributes:
        rider_id: Unique identifier.
        x: Current horizontal position.
        y: Current vertical position.
        speed: Movement speed in units per tick.
        state: Integer state (0 idle, 1 picking up, 2 delivering).
        orders: Assigned orders (list of Order objects).
        special_case: True while moving straight toward a target that
            shares a row or column with the rider.
        route: Remaining waypoints for the current leg.
        log: Chronological list of status-change records.
    """

    def __init__(self, rider_id: int, x: int = DEFAULT_X,
                 y: int = DEFAULT_Y, speed: int = DEFAULT_SPEED) -> None:
        """Create a rider at a starting position and log its spawn.

        Args:
            rider_id: Unique identifier.
            x: Initial horizontal coordinate (default 450).
            y: Initial vertical coordinate (default 450).
            speed: Movement speed in units per tick (default 10).

        Raises:
            ValueError: If speed is not positive.
        """
        if int(speed) <= 0:
            raise ValueError("Rider speed must be positive")
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed)
        self.state = STATE_IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.route: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self._logged_order_ids: Set[int] = set()
        self._record("spawn", None)
        logger.info("Rider R%d spawned at (%d, %d)",
                    self.rider_id, self.x, self.y)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def position(self) -> Point:
        """Return the current (x, y) position."""
        return (self.x, self.y)

    @property
    def current_order(self) -> Optional[Any]:
        """Return the order being served, or None if the queue is empty."""
        return self.orders[0] if self.orders else None

    @property
    def state_name(self) -> str:
        """Return a human-readable state name."""
        return STATE_NAMES.get(self.state, "unknown")

    def to_dict(self, include_log: bool = False) -> Dict[str, Any]:
        """Serialize the rider to a dictionary.

        Args:
            include_log: Whether to include the full event log.

        Returns:
            Dictionary representation of the rider.
        """
        data: Dict[str, Any] = {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": self.state_name,
            "order_ids": [order.id for order in self.orders],
            "special_case": self.special_case,
        }
        if include_log:
            data["log"] = list(self.log)
        return data

    # ------------------------------------------------------------------
    # Logging
    # ------------------------------------------------------------------
    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change record to the rider log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order ID, or None.
        """
        self.log.append({
            "time": current_tick(),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })

    # ------------------------------------------------------------------
    # Order handling
    # ------------------------------------------------------------------
    def on_order_added(self) -> None:
        """Synchronize state after orders were appended to ``orders``.

        Logs an ``accepted_order`` event for each new order and moves an idle
        rider into the picking-up state. Safe to call repeatedly.
        """
        for order in self.orders:
            if order.id not in self._logged_order_ids:
                self._logged_order_ids.add(order.id)
                self._record("accepted_order", order.id)
                logger.info("R%d accepted order #%d",
                            self.rider_id, order.id)
        if self.state == STATE_IDLE and self.orders:
            self.state = STATE_PICKING_UP
            self.orders[0].status = "picking_up"
            self.route = []

    def _current_target(self) -> Optional[Point]:
        """Return the waypoint destination for the current state."""
        order = self.current_order
        if order is None:
            return None
        if self.state == STATE_PICKING_UP:
            return order.res_pos
        if self.state == STATE_DELIVERING:
            return order.cus_pos
        return None

    def _ensure_route(self, occupied: Optional[Set[Point]] = None) -> None:
        """Plan a route to the current target if no route exists."""
        if self.state == STATE_IDLE or self.route:
            return
        target = self._current_target()
        if target is None:
            return
        self.route = PathPlanner.plan(self.position, target, occupied)
        self.special_case = (self.x == target[0] or self.y == target[1])

    def _on_arrival(self, occupied: Optional[Set[Point]] = None) -> None:
        """Handle reaching the end of the current leg.

        Picking up: the rider arrives at the restaurant and starts delivering.
        Delivering: the rider delivers the order, is released from it, and
        either starts the next order or returns to idle.
        """
        order = self.current_order
        if order is None:
            self.state = STATE_IDLE
            self.route = []
            return
        tick = current_tick()
        if self.state == STATE_PICKING_UP:
            order.mark_picked_up(tick)
            self._record("arrived_at_merchant", order.id)
            logger.info("R%d picked up order #%d at tick %d",
                        self.rider_id, order.id, tick)
            self.state = STATE_DELIVERING
        elif self.state == STATE_DELIVERING:
            order.complete(tick)
            self._record("delivered_to_customer", order.id)
            logger.info("R%d delivered order #%d at tick %d",
                        self.rider_id, order.id, tick)
            self.orders.pop(0)
            self._logged_order_ids.discard(order.id)
            if self.orders:
                self.state = STATE_PICKING_UP
                self.orders[0].status = "picking_up"
            else:
                self.state = STATE_IDLE
        self.route = []
        self._ensure_route(occupied)

    # ------------------------------------------------------------------
    # Movement
    # ------------------------------------------------------------------
    def move(self, occupied: Optional[Set[Point]] = None) -> None:
        """Advance the rider by one tick.

        Handles order registration, route following, and state transitions
        on arrival.

        Args:
            occupied: Points currently occupied by other riders, used to
                avoid path conflicts when choosing a route corner.
        """
        self.on_order_added()
        if self.state == STATE_IDLE:
            self.route = []
            return
        self._ensure_route(occupied)
        if self.route:
            target = self.route[0]
            self.x, self.y = PathPlanner.step(self.position, target,
                                              self.speed)
            if self.position == target:
                self.route.pop(0)
        if not self.route:
            self._on_arrival(occupied)
