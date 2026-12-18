"""Rider model: state machine, movement along streets and event logging."""

import logging
from typing import Any, Dict, List, Optional, Tuple

import config
import globalvar
from order_model import Order
from path_planner import PathPlanner

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


class Rider:
    """A delivery rider that serves orders from ``self.orders``.

    An order is assigned to a rider by appending it to ``rider.orders``
    (see ``order.assign_order_to_rider``). Each call to :meth:`move`
    advances the rider by one tick.

    State transitions:
        idle (0) -> picking up (1) when an order is assigned,
        picking up (1) -> delivering (2) on reaching the restaurant,
        delivering (2) -> idle (0) on delivering the order.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Units moved per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; the first one is the active order.
        special_case: True while the rider moves straight up/down to its target.
        ticks: Number of move() calls made by this rider.
        log: Event dictionaries with exactly the keys "event" and "order_id".
        history: Detailed event dictionaries with keys event, order_id,
            time, x, y and state (used for display).
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider at the default start position.

        Args:
            rider_id: Unique identifier issued by the system.
        """
        self.rider_id: int = int(rider_id)
        self.x: int = config.RIDER_START_X
        self.y: int = config.RIDER_START_Y
        self.speed: int = int(globalvar.get_value("rider_speed", config.RIDER_SPEED))
        self.state: int = config.STATE_IDLE
        self.orders: List[Order] = []
        self.special_case: bool = False
        self.ticks: int = 0
        self.log: List[Dict[str, Any]] = []
        self.history: List[Dict[str, Any]] = []
        self._planner = PathPlanner()
        self._route: Optional[List[Point]] = None
        self._route_target: Optional[Point] = None
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def state_name(self) -> str:
        """Human-readable state name."""
        return config.STATE_NAMES.get(self.state, "unknown")

    def move(self) -> None:
        """Advance the rider by one tick, handling state transitions.

        An idle rider that has an assigned order starts picking up within
        the same tick and moves towards the restaurant immediately.
        """
        self.ticks += 1
        if not self.orders:
            self._force_idle()
            return

        order = self.orders[0]
        if self.state == config.STATE_IDLE:
            self.state = config.STATE_PICKING_UP
            self._clear_route()
            order.status = Order.STATUS_PICKING_UP
            self._record("accepted_order", order.id)

        if self.state == config.STATE_PICKING_UP:
            if self._travel_towards(order.res_pos):
                self.state = config.STATE_DELIVERING
                self._clear_route()
                order.status = Order.STATUS_DELIVERING
                self._record("arrived_at_merchant", order.id)
            return

        if self.state == config.STATE_DELIVERING:
            if self._travel_towards(order.cus_pos):
                self._complete_current_order()

    def _complete_current_order(self) -> None:
        """Finish the active order, release the rider and log the delivery."""
        order = self.orders.pop(0)
        order.complete(self._now())
        completed = globalvar.get_value("completed_orders")
        if completed is None:
            completed = []
            globalvar.set_value("completed_orders", completed)
        completed.append(order)
        self._record("delivered_to_customer", order.id)
        self.state = config.STATE_IDLE
        self.special_case = False
        self._clear_route()

    def _travel_towards(self, target: Point) -> bool:
        """Move one tick towards ``target`` along the planned route.

        Returns:
            True if the rider is at the target after moving.
        """
        position = self.position
        if self._route is None or self._route_target != target:
            route = self._planner.plan(position, target)
            self._route = route.waypoints[1:]
            self._route_target = target
        self.special_case = self._planner.is_directly_above_or_below(position, target)
        new_position, self._route = self._planner.step_along(
            position, self._route, self.speed)
        self.x, self.y = new_position
        return new_position == target

    def _force_idle(self) -> None:
        """Keep an idle rider without orders in state 0 and clear its route."""
        self.state = config.STATE_IDLE
        self.special_case = False
        self._clear_route()

    def _clear_route(self) -> None:
        """Forget the cached route so it is re-planned on the next move."""
        self._route = None
        self._route_target = None

    def _now(self) -> int:
        """Return the current tick: the larger of the global clock and this rider's ticks."""
        global_time = int(globalvar.get_value("simulated_time", 0))
        return max(global_time, self.ticks)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the log and the detailed history."""
        self.log.append({"event": event, "order_id": order_id})
        self.history.append({
            "event": event,
            "order_id": order_id,
            "time": self._now(),
            "x": self.x,
            "y": self.y,
            "state": self.state,
        })
        logger.debug("Rider R%d %s order=%s at (%d,%d)",
                     self.rider_id, event, order_id, self.x, self.y)

    def __repr__(self) -> str:
        return (f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
                f"state={self.state_name}, orders={len(self.orders)})")
