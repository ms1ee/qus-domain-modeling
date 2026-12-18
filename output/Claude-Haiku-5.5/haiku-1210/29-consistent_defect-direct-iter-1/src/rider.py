"""Rider model: state machine, movement along streets, and event logging.

Rider states:
    0 = idle, 1 = picking up (heading to restaurant),
    2 = delivering (heading to customer).

Order statuses handled by the rider:
    "assigned" -> "picking_up" -> "delivering" -> "completed".
"""

from typing import Any, Dict, List, Optional, Set, Tuple

from globalvar import get_value
from order_model import Order
from path_planner import PathPlanner

Point = Tuple[int, int]

DEFAULT_RIDER_SPEED = 20
SPAWN_POSITION: Point = (400, 400)
MAX_WAIT_TICKS = 3


def _current_tick() -> int:
    """Return the current simulation tick from the global store."""
    return int(get_value("tick", 0) or 0)


class Rider:
    """A delivery rider that serves orders along the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: 0 = idle, 1 = picking up, 2 = delivering.
        orders: All orders ever assigned, including completed ones (history).
        special_case: True while moving in a straight line toward a target that
            is directly above, below, or beside the rider.
        log: Chronological list of event dictionaries with keys ``"event"``,
            ``"order_id"``, ``"tick"``, and ``"location"``.
    """

    IDLE = 0
    PICKING_UP = 1
    DELIVERING = 2

    STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

    def __init__(
        self,
        rider_id: int,
        x: int = SPAWN_POSITION[0],
        y: int = SPAWN_POSITION[1],
        speed: int = DEFAULT_RIDER_SPEED,
    ) -> None:
        """Create a rider at a road position and log its spawn event.

        Args:
            rider_id: Unique rider identifier.
            x: Initial x coordinate (default 400).
            y: Initial y coordinate (default 400).
            speed: Movement speed in units per tick (default 20).
        """
        self.rider_id: int = int(rider_id)
        self.x: int = int(x)
        self.y: int = int(y)
        self.speed: int = int(speed)
        self.state: int = self.IDLE
        self.orders: List[Order] = []
        self.special_case: bool = False
        self.log: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._wait_ticks: int = 0
        self._record("spawn", None)

    # ------------------------------------------------------------------
    # Accessors
    # ------------------------------------------------------------------
    @property
    def location(self) -> Point:
        """Current position ``(x, y)``."""
        return (self.x, self.y)

    def active_orders(self) -> List[Order]:
        """Return orders that are not yet completed."""
        return [order for order in self.orders if order.status != Order.COMPLETED]

    def completed_orders(self) -> List[Order]:
        """Return the delivery history of completed orders."""
        return [order for order in self.orders if order.status == Order.COMPLETED]

    def _current_order(self) -> Optional[Order]:
        """Return the order currently being worked on (first non-completed)."""
        for order in self.orders:
            if order.status in (Order.ASSIGNED, Order.PICKING_UP, Order.DELIVERING):
                return order
        return None

    def _next_unstarted(self) -> Optional[Order]:
        """Return the first assigned order that has not been started yet."""
        for order in self.orders:
            if order.status == Order.ASSIGNED:
                return order
        return None

    # ------------------------------------------------------------------
    # State machine and movement
    # ------------------------------------------------------------------
    def move(self) -> None:
        """Advance the rider by one tick.

        Handles all state transitions and their log entries:
            * idle -> picking up when a new order is assigned
              (event ``"accepted_order"``).
            * picking up -> delivering on reaching the restaurant
              (event ``"arrived_at_merchant"``).
            * delivering -> idle, or -> picking up for the next queued order,
              on completing delivery (event ``"delivered_to_customer"``).
        """
        tick = _current_tick()
        if self.state == self.IDLE:
            next_order = self._next_unstarted()
            if next_order is None:
                self.special_case = False
                return
            self._start_order(next_order, tick)

        order = self._current_order()
        if order is None:
            self.state = self.IDLE
            return

        target = order.res_pos if self.state == self.PICKING_UP else order.cus_pos
        self._advance_towards(target)
        if self.location != target:
            return

        if self.state == self.PICKING_UP:
            order.mark_picking_up_done = None  # placeholder removed below
            self.state = self.DELIVERING
            order.mark_delivering()
            self._record("arrived_at_merchant", order.id, tick)
        else:
            order.mark_completed(tick)
            self.state = self.IDLE
            self._record("delivered_to_customer", order.id, tick)
            next_order = self._next_unstarted()
            if next_order is not None:
                self._start_order(next_order, tick)

    def _start_order(self, order: Order, tick: int) -> None:
        """Begin working on an assigned order.

        Args:
            order: The order to start.
            tick: Current simulation tick.
        """
        order.mark_picking_up()
        self.state = self.PICKING_UP
        self._record("accepted_order", order.id, tick)

    def _advance_towards(self, target: Point) -> None:
        """Move one tick toward ``target`` along streets with conflict avoidance.

        Riders that are moving block the cells of other moving riders. If a
        rider is blocked for more than ``MAX_WAIT_TICKS`` consecutive ticks, it
        ignores blocking for one step to break potential deadlocks.

        Args:
            target: Destination point.
        """
        start = self.location
        if start == target:
            self._wait_ticks = 0
            return

        blocked: Set[Point] = {
            rider.location
            for rider in (get_value("riders") or [])
            if rider is not self and rider.state != self.IDLE
        }
        new_x, new_y = self._planner.step(
            self.x, self.y, target[0], target[1], self.speed, blocked=blocked
        )
        if (new_x, new_y) == start:
            self._wait_ticks += 1
            if self._wait_ticks > MAX_WAIT_TICKS:
                new_x, new_y = self._planner.step(
                    self.x, self.y, target[0], target[1], self.speed, blocked=None
                )
                self._wait_ticks = 0
            if (new_x, new_y) == start:
                return
        else:
            self._wait_ticks = 0

        self.x, self.y = new_x, new_y
        self.special_case = self.x == target[0] or self.y == target[1]

    def _record(self, event: str, order_id: Optional[int], tick: Optional[int] = None) -> None:
        """Append an event to the rider's log.

        Args:
            event: Event name (``spawn``, ``accepted_order``,
                ``arrived_at_merchant``, ``delivered_to_customer``).
            order_id: Related order identifier, or ``None``.
            tick: Tick of the event; defaults to the current tick.
        """
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": _current_tick() if tick is None else tick,
                "location": self.location,
            }
        )

    def to_dict(self) -> Dict[str, Any]:
        """Serialise the rider to a JSON-compatible dictionary.

        Returns:
            Dictionary with rider attributes and order IDs.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
        }

    def __repr__(self) -> str:
        return (
            f"Rider(rider_id={self.rider_id}, location={self.location}, "
            f"state={self.state}, orders={len(self.orders)})"
        )
