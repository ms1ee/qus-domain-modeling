"""Rider model: state machine, street-based movement and event logging.

Rider states:
    0 = idle, 1 = picking up (heading to restaurant),
    2 = delivering (heading to customer).

Riders start on a road point between two locations. Each call to ``move()``
advances the rider by one simulated tick.
"""

from __future__ import annotations

import math
from typing import Any, Dict, List, Optional, Set, Tuple

import globalvar
from config import SETTINGS, SPEED_CHOICES
from path_planner import PathPlanner, manhattan

Point = Tuple[int, int]

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

_PLANNER = PathPlanner()


def spawn_point(rider_id: int) -> Point:
    """Choose a starting road point for a rider.

    Spawn points are road points between locations (not restaurant or
    customer locations), ordered from the map centre outwards.

    Args:
        rider_id: Non-negative rider identifier.

    Returns:
        A road point (x, y) where exactly one coordinate is a multiple of 100.
    """
    nodes = _PLANNER.all_road_midpoints()
    return nodes[rider_id % len(nodes)]


class Rider:
    """A delivery rider that moves along streets and carries orders."""

    def __init__(self, rider_id: int, speed: Optional[int] = None) -> None:
        """Create a rider on a road with an initial idle state.

        Args:
            rider_id: Unique non-negative identifier (the ID counter starts at 0).
            speed: Movement speed in units per tick. Defaults to a value from
                ``SPEED_CHOICES`` derived from the ID.

        Raises:
            ValueError: If the ID is not a non-negative integer or the speed
                is not a positive integer.
        """
        if isinstance(rider_id, bool) or not isinstance(rider_id, int) or rider_id < 0:
            raise ValueError("rider_id must be a non-negative integer")
        if speed is None:
            speed = SPEED_CHOICES[rider_id % len(SPEED_CHOICES)]
        if int(speed) <= 0:
            raise ValueError("speed must be a positive integer")

        self.rider_id: int = rider_id
        self.x, self.y = spawn_point(rider_id)
        self.speed: int = int(speed)
        self.state: int = IDLE
        self.orders: List[Any] = []
        self.special_case: bool = False
        self.total_distance: int = 0
        self.log: List[Dict[str, Any]] = []
        self._path: List[Point] = []
        self._target: Optional[Point] = None
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Current (x, y) location."""
        return self.x, self.y

    def move(self) -> None:
        """Advance this rider by one tick.

        Handles order acceptance (idle -> picking up), arrival at the
        restaurant (picking up -> delivering), and delivery completion
        (delivering -> idle). The route is always checked against the
        rider's actual position so that a stale path never moves the rider.
        """
        if not self.orders:
            if self.state != IDLE:
                self.reset_to_idle()
            return

        if self.state == IDLE:
            order = self.orders[0]
            self.state = PICKING_UP
            order.mark_accepted(self._now())
            self._record("accepted_order", order.id)
            self._set_target(order.res_pos)

        self._ensure_route()
        self._advance()
        self._resolve_arrivals()

    def reset_to_idle(self) -> None:
        """Force the rider back to the idle state and clear its route."""
        self.state = IDLE
        self._path = []
        self._target = None
        self.special_case = False

    def route_preview(self) -> List[Point]:
        """Return the planned route through all currently assigned orders.

        Returns:
            Ordered list of points (may be empty).
        """
        points: List[Point] = list(self._path)
        current = self._path[-1] if self._path else (self.x, self.y)
        for stop in self._pending_stops():
            points.extend(self._route(current, stop, None))
            current = stop
        return points

    def to_dict(self) -> Dict[str, Any]:
        """Return a JSON-serialisable snapshot of the rider."""
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "state_name": STATE_NAMES[self.state],
            "orders": [order.id for order in self.orders],
            "special_case": self.special_case,
            "total_distance": self.total_distance,
            "log": list(self.log),
        }

    def __repr__(self) -> str:
        return (
            f"Rider(id={self.rider_id}, pos=({self.x},{self.y}), "
            f"state={STATE_NAMES[self.state]}, orders={len(self.orders)})"
        )

    # ------------------------------------------------------------------ #
    # Internal helpers
    # ------------------------------------------------------------------ #
    def _now(self) -> int:
        """Return the current simulated tick."""
        return int(globalvar.get_value("tick", 0))

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        self.log.append(
            {
                "time": self._now(),
                "event": event,
                "order_id": order_id,
                "rider_id": self.rider_id,
                "x": self.x,
                "y": self.y,
                "state": STATE_NAMES[self.state],
            }
        )

    @staticmethod
    def _route(start: Point, goal: Point, avoid: Optional[Set[Point]]) -> List[Point]:
        """Return a unit-step route from ``start`` to ``goal``.

        Street-based planning is used when the start is on a road. A start
        that is off the road (for example, a point placed near a restaurant)
        is connected to the goal by a direct x-then-y path so that movement
        never fails.
        """
        if _PLANNER.is_on_road(*start) and _PLANNER.is_intersection(*goal):
            return _PLANNER.plan(start, goal, avoid=avoid)
        route: List[Point] = []
        x, y = start
        while x != goal[0]:
            x += 1 if goal[0] > x else -1
            route.append((x, y))
        while y != goal[1]:
            y += 1 if goal[1] > y else -1
            route.append((x, y))
        return route

    def _set_target(self, goal: Point) -> None:
        """Plan a path from the current position to ``goal``."""
        self._target = goal
        self._path = self._route((self.x, self.y), goal, self._occupied_by_others())
        self.special_case = bool(self._path) and (self.x == goal[0] or self.y == goal[1])

    def _ensure_route(self) -> None:
        """Replan if the stored path does not continue from the current position."""
        if self._target is None or self.position == self._target:
            return
        if not self._path or manhattan(self.position, self._path[0]) != 1:
            self._set_target(self._target)

    def _occupied_by_others(self) -> Set[Point]:
        """Return the positions currently occupied by other riders."""
        riders = globalvar.get_value("riders", []) or []
        return {rider.position for rider in riders if rider is not self}

    def _advance(self) -> None:
        """Move up to ``speed`` unit steps along the planned path."""
        budget = self.speed
        while budget > 0 and self._path:
            self.x, self.y = self._path.pop(0)
            self.total_distance += 1
            budget -= 1

    def _resolve_arrivals(self) -> None:
        """Process restaurant arrival and delivery completion once the path ends."""
        for _ in range(3):  # bounded to avoid any chance of looping
            if self._path or not self.orders:
                return
            order = self.orders[0]
            here = self.position
            if self.state == PICKING_UP and here == order.res_pos:
                self.state = DELIVERING
                order.mark_picked_up(self._now())
                self._record("arrived_at_merchant", order.id)
                self._set_target(order.cus_pos)
            elif self.state == DELIVERING and here == order.cus_pos:
                self._complete_order(order)
                return
            else:
                return

    def _complete_order(self, order: Any) -> None:
        """Finish an order, release the rider and credit the delivery fee."""
        order.complete(self._now())
        self._record("delivered_to_customer", order.id)
        if order in self.orders:
            self.orders.remove(order)
        self.reset_to_idle()
        funds = int(globalvar.get_value("funds", 0))
        globalvar.set_value("funds", funds + int(SETTINGS["delivery_fee"]))

    def _pending_stops(self) -> List[Point]:
        """Return the restaurant/customer stops not yet covered by the current path."""
        stops: List[Point] = []
        for index, order in enumerate(self.orders):
            if index == 0 and self.state == DELIVERING:
                continue  # current path already leads to the customer
            if index == 0 and self.state == PICKING_UP:
                stops.append(order.cus_pos)  # current path leads to the restaurant
            else:
                stops.append(order.res_pos)
                stops.append(order.cus_pos)
        return stops


def estimated_ticks(distance: int, speed: int) -> int:
    """Return the number of ticks needed to cover ``distance`` units."""
    if speed <= 0:
        return 0
    return int(math.ceil(distance / speed))
