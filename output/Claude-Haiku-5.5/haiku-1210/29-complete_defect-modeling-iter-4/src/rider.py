"""Rider model: state machine, movement and status logging.

A rider follows the process idle -> picking up -> delivering -> idle. Orders
are assigned by appending them to ``rider.orders``; the first call to
:meth:`Rider.move` after an assignment moves the rider into the picking-up
state. Every key status change is recorded in ``rider.log``.
"""

from typing import Any, Dict, List, Optional, Tuple

from config import get_param
from globalvar import current_tick, get_value
from order_model import (
    STATUS_DELIVERING,
    STATUS_PICKING_UP,
    Order,
)
from path_planner import PathPlanner

Point = Tuple[int, int]

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2

STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first one is the current order.
        special_case: True when the current leg is a straight run that is
            directly above/below (or beside) its target.
        route: Remaining waypoints of the current leg.
        log: Status change records (dicts with "event" and "order_id").
    """

    def __init__(
        self,
        rider_id: int,
        x: int = 0,
        y: int = 0,
        speed: Optional[int] = None,
    ) -> None:
        """Create a rider and record its spawn.

        Args:
            rider_id: Unique identifier.
            x: Initial x coordinate (default: street intersection 0).
            y: Initial y coordinate (default: street intersection 0).
            speed: Movement speed; defaults to the ``default_speed`` parameter.

        Raises:
            ValueError: If the speed is not positive.
        """
        self.rider_id = int(rider_id)
        self.x = int(x)
        self.y = int(y)
        self.speed = int(speed) if speed is not None else int(get_param("default_speed"))
        if self.speed <= 0:
            raise ValueError("rider speed must be positive")
        self.state = STATE_IDLE
        self.orders: List[Order] = []
        self.special_case = False
        self.route: List[Point] = []
        self.planner = PathPlanner()
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Return the current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Return a human-readable name of the current state."""
        return STATE_NAMES.get(self.state, "unknown")

    def current_order(self) -> Optional[Order]:
        """Return the order being served, or None when none is assigned."""
        return self.orders[0] if self.orders else None

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status record to the rider log.

        Args:
            event: Event name such as "accepted_order".
            order_id: Related order id, or None.
        """
        entry = {
            "event": event,
            "order_id": order_id,
            "time": current_tick(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
            "rider_id": self.rider_id,
        }
        self.log.append(entry)

    def _plan_to(self, target: Point) -> None:
        """Compute the route to ``target`` and set the special-case flag.

        Args:
            target: Destination point.
        """
        route = self.planner.plan(self.position, target, speed=self.speed)
        self.route = route.path_points[1:]
        self.special_case = self.x == target[0] or self.y == target[1]

    def _travel(self, budget: int) -> int:
        """Move along the planned route using up to ``budget`` units.

        Args:
            budget: Distance units available this tick.

        Returns:
            The unused part of the budget.
        """
        while budget > 0 and self.route:
            tx, ty = self.route[0]
            dx, dy = tx - self.x, ty - self.y
            if dx == 0 and dy == 0:
                self.route.pop(0)
                continue
            if dx != 0:
                step = min(budget, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(budget, abs(dy))
                self.y += step if dy > 0 else -step
            budget -= step
            if (self.x, self.y) == (tx, ty):
                self.route.pop(0)
        return budget

    def _start_pickup(self) -> None:
        """Enter the picking-up state for the current order."""
        order = self.current_order()
        if order is None:
            return
        self.state = STATE_PICKING_UP
        order.status = STATUS_PICKING_UP
        self._record("accepted_order", order.id)
        self._plan_to(order.res_pos)

    def _arrive_at_merchant(self, order: Order) -> None:
        """Handle arrival at the restaurant and head to the customer.

        Args:
            order: The order being served.
        """
        self.state = STATE_DELIVERING
        order.status = STATUS_DELIVERING
        self._record("arrived_at_merchant", order.id)
        self._plan_to(order.cus_pos)

    def _deliver(self, order: Order) -> None:
        """Complete delivery of the current order and release resources.

        Args:
            order: The order being delivered.
        """
        self._record("delivered_to_customer", order.id)
        order.complete(current_tick())
        self.orders.pop(0)
        self.route = []
        system = get_value("system")
        if system is not None:
            system.add_funds(int(get_param("delivery_fee")))
        if self.orders:
            self._start_pickup()
        else:
            self.state = STATE_IDLE
            self.special_case = False

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles idle-to-picking-up transitions when an order is assigned,
        movement along the route, arrival at the restaurant (picking up to
        delivering) and delivery completion (delivering to idle, or straight
        on to the next queued order).
        """
        if not self.orders:
            self.state = STATE_IDLE
            self.route = []
            return
        if self.state == STATE_IDLE:
            self._start_pickup()
        budget = self.speed
        while True:
            budget = self._travel(budget)
            if self.route:
                return
            order = self.current_order()
            if order is None:
                self.state = STATE_IDLE
                self.route = []
                return
            if self.state == STATE_PICKING_UP:
                self._arrive_at_merchant(order)
            elif self.state == STATE_DELIVERING:
                self._deliver(order)
            else:
                return
            if self.state == STATE_IDLE:
                return

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable description of the rider.

        Returns:
            Dictionary with the rider's attributes and assigned order ids.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "order_ids": [order.id for order in self.orders],
            "log": list(self.log),
        }
