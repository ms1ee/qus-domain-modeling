"""Rider model: state machine, street-following movement and event logging."""

import logging
from typing import Any, Dict, List, Tuple

import config
import globalvar
from grid import GridMap
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

_GRID = GridMap()
_PLANNER = PathPlanner(_GRID)
SPAWN_STRIDE = 13

Point = Tuple[int, int]


def _current_tick() -> int:
    """Return the current simulated tick from the global store."""
    return int(globalvar.get_value("current_tick", 0) or 0)


class Rider:
    """A delivery rider that moves along streets and serves orders.

    State machine:
        IDLE (0) -> PICKING_UP (1) when an order is accepted;
        PICKING_UP (1) -> DELIVERING (2) on arrival at the restaurant;
        DELIVERING (2) -> IDLE (0) on delivery to the customer.

    Orders are assigned by appending them to :attr:`orders`. The first order in
    the list is the active one; further orders are queued.

    Riders may share streets. Movement is never blocked, so no rider can
    deadlock another; path conflicts are avoided by the assignment scorer,
    which balances load across riders.
    """

    def __init__(self, rider_id: int) -> None:
        """Create an idle rider on a street intersection.

        Args:
            rider_id: Unique integer identifier.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = _GRID.spawn_point(self.rider_id * SPAWN_STRIDE)
        self.speed = config.BASE_SPEED + config.SPEED_STEP * (self.rider_id % 3)
        self.state = IDLE
        self.orders: List[Any] = []
        self.special_case = False
        self.path: List[Point] = []
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    def move(self) -> None:
        """Advance this rider by one tick.

        Accepts the next queued order when idle, then travels up to ``speed``
        units along the planned route, processing arrivals as they happen.
        """
        if self.state != IDLE and not self.orders:
            logger.warning("Rider #%d busy without orders; resetting", self.rider_id)
            self._reset_idle()
        if self.state == IDLE:
            if not self.orders:
                return
            self._accept(self.orders[0])
        if self.state != IDLE:
            self._travel()

    def _accept(self, order: Any) -> None:
        """Accept an order: switch to picking up and plan the route to the restaurant."""
        order.status = "picking_up"
        self.state = PICKING_UP
        self._plan_to(order.res_pos)
        self._record("accepted_order", order.id)

    def _travel(self) -> None:
        """Spend this tick's movement budget, handling arrivals along the way."""
        remaining = self.speed
        while True:
            if self.path:
                if remaining <= 0:
                    return
                remaining = self._step(remaining)
                if self.path:
                    return
            # The current waypoint chain is exhausted: we have arrived.
            if not self.orders:
                self._reset_idle()
                return
            order = self.orders[0]
            if self.state == PICKING_UP:
                self.state = DELIVERING
                order.status = "delivering"
                self._plan_to(order.cus_pos)
                self._record("arrived_at_merchant", order.id)
            elif self.state == DELIVERING:
                self._complete(order)
                return
            else:
                return

    def _step(self, budget: int) -> int:
        """Move along the current path using at most ``budget`` units.

        Args:
            budget: Movement units available this tick.

        Returns:
            The unused part of the budget.
        """
        remaining = budget
        while self.path and remaining > 0:
            tx, ty = self.path[0]
            if (self.x, self.y) == (tx, ty):
                self.path.pop(0)
                continue
            dx = tx - self.x
            dy = ty - self.y
            if dx != 0:
                step = min(remaining, abs(dx))
                self.x += step if dx > 0 else -step
            else:
                step = min(remaining, abs(dy))
                self.y += step if dy > 0 else -step
            remaining -= step
            if (self.x, self.y) == (tx, ty):
                self.path.pop(0)
        return remaining

    def _plan_to(self, target: Point) -> None:
        """Compute the street route to ``target`` and update the special-case flag."""
        tx, ty = target
        self.path = _PLANNER.plan((self.x, self.y), (tx, ty))
        # Special case: the rider is directly above or below the target.
        self.special_case = self.x == tx and self.y != ty

    def _complete(self, order: Any) -> None:
        """Finish an order, release the rider and credit the delivery fee."""
        order.complete(_current_tick())
        if order in self.orders:
            self.orders.remove(order)
        self._reset_idle()
        funds = int(globalvar.get_value("funds", 0))
        globalvar.set_value("funds", funds + config.DELIVERY_FEE)
        self._record("delivered_to_customer", order.id)

    def _reset_idle(self) -> None:
        """Return the rider to the idle state with no route."""
        self.state = IDLE
        self.path = []
        self.special_case = False

    def _record(self, event: str, order_id: Any) -> None:
        """Append an entry to the rider's event log.

        Args:
            event: One of "spawn", "accepted_order", "arrived_at_merchant",
                "delivered_to_customer".
            order_id: Related order ID, or None.
        """
        self.log.append(
            {
                "tick": _current_tick(),
                "event": event,
                "order_id": order_id,
                "rider_id": self.rider_id,
                "state": self.state,
                "x": self.x,
                "y": self.y,
            }
        )
