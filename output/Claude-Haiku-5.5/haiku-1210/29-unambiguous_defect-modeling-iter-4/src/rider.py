"""Rider entity: position, state machine, movement and order execution."""

from __future__ import annotations

import random
from typing import Any

import globalvar
from config import CONFIG
from path_planner import PathPlanner, Route, is_road_point, manhattan

IDLE = 0
PICKING_UP = 1
DELIVERING = 2

STATE_NAMES: dict[int, str] = {
    IDLE: "idle",
    PICKING_UP: "picking up",
    DELIVERING: "delivering",
}


class Rider:
    """A delivery rider that moves along streets and executes orders.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current coordinates.
        speed: Movement speed in units per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; orders[0] is the active one.
        special_case: True when the rider is off-street or yielding.
        log: Event records with keys "event" and "order_id" (plus details).
        route: The most recently planned Route.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on a random street intersection.

        Args:
            rider_id: Unique identifier assigned by the system.
        """
        self.rider_id: int = rider_id
        self.x, self.y = self._random_road_point()
        self.speed: int = random.randint(CONFIG["min_speed"], CONFIG["max_speed"])
        self.state: int = IDLE
        self.orders: list[Any] = []
        self.special_case: bool = False
        self.log: list[dict[str, Any]] = []
        self.route: Route | None = None
        self._planner = PathPlanner()
        self._waypoints: list[tuple[int, int]] = []
        self._waypoint_target: tuple[int, int] | None = None
        self._record("spawn", None)

    @staticmethod
    def _random_road_point() -> tuple[int, int]:
        """Pick a random street intersection on the grid.

        Returns:
            Coordinates of an intersection (multiples of the cell size).
        """
        cell = CONFIG["cell_size"]
        dim = CONFIG["grid_dimension"]
        return random.randint(0, dim) * cell, random.randint(0, dim) * cell

    @property
    def position(self) -> tuple[int, int]:
        """Current (x, y) position."""
        return (self.x, self.y)

    def current_target(self) -> tuple[int, int] | None:
        """Return the location the rider is currently heading to.

        Returns:
            Restaurant position while picking up, customer position while
            delivering, otherwise None.
        """
        if not self.orders:
            return None
        if self.state == PICKING_UP:
            return self.orders[0].res_pos
        if self.state == DELIVERING:
            return self.orders[0].cus_pos
        return None

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles the state transitions:
            idle -> picking up when an order is present (logs accepted_order),
            picking up -> delivering on reaching the restaurant
                (logs arrived_at_merchant),
            delivering -> idle on reaching the customer
                (logs delivered_to_customer and completes the order).
        """
        tick = globalvar.get_value("current_tick", 0)
        if not self.orders:
            self.state = IDLE
            self._waypoints = []
            self._waypoint_target = None
            self.special_case = False
            return
        if self.state == IDLE:
            self.state = PICKING_UP
            self.orders[0].status = "picking_up"
            self._record("accepted_order", self.orders[0].id)
        target = self.current_target()
        if target is None:
            return
        if (self.x, self.y) == target:
            self._handle_arrival(tick)
            return
        self._advance_towards(target)

    def _handle_arrival(self, tick: int) -> None:
        """Process arrival at the current target location.

        Args:
            tick: Current simulation tick.
        """
        order = self.orders[0]
        self._waypoints = []
        self._waypoint_target = None
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.status = "delivering"
            self._record("arrived_at_merchant", order.id)
        elif self.state == DELIVERING:
            self.orders.pop(0)
            order.complete(tick)
            system = globalvar.get_value("system")
            if system is not None:
                system.add_income(CONFIG["delivery_fee"])
            self._record("delivered_to_customer", order.id)
            if self.orders:
                self.state = PICKING_UP
                self.orders[0].status = "picking_up"
                self._record("accepted_order", self.orders[0].id)
            else:
                self.state = IDLE
                self.special_case = False

    def _advance_towards(self, target: tuple[int, int]) -> None:
        """Move along the planned route toward the target for one tick.

        The route is re-planned whenever the target changes. Riders with a
        higher id yield to moving riders with a lower id standing on the next
        waypoint; because waiting only follows decreasing ids, no deadlock
        cycle can form.

        Args:
            target: Current destination.
        """
        if self._waypoint_target != target:
            self.route = self._planner.plan((self.x, self.y), target)
            self._waypoints = list(self.route.points[1:])
            self._waypoint_target = target
        blocked = False
        remaining = self.speed
        while remaining > 0 and self._waypoints:
            waypoint = self._waypoints[0]
            distance = manhattan((self.x, self.y), waypoint)
            if distance == 0:
                self._waypoints.pop(0)
                continue
            if distance <= remaining:
                if self._is_blocked(waypoint):
                    blocked = True
                    break
                self.x, self.y = waypoint
                remaining -= distance
                self._waypoints.pop(0)
            else:
                self._step_towards(waypoint, remaining)
                remaining = 0
        self.special_case = blocked or not is_road_point(self.x, self.y)

    def _step_towards(self, waypoint: tuple[int, int], amount: int) -> None:
        """Move up to ``amount`` units toward a waypoint, x axis first.

        Args:
            waypoint: Point to move toward.
            amount: Maximum distance to travel.
        """
        dx = waypoint[0] - self.x
        if dx != 0 and amount > 0:
            step = min(abs(dx), amount)
            self.x += step if dx > 0 else -step
            amount -= step
        dy = waypoint[1] - self.y
        if dy != 0 and amount > 0:
            step = min(abs(dy), amount)
            self.y += step if dy > 0 else -step

    def _is_blocked(self, point: tuple[int, int]) -> bool:
        """Check whether a higher-priority moving rider occupies a point.

        Args:
            point: Waypoint the rider wants to enter.

        Returns:
            True if the rider must wait this tick.
        """
        for other in globalvar.get_value("riders", []) or []:
            if other is self:
                continue
            if (
                other.rider_id < self.rider_id
                and other.state != IDLE
                and other.position == point
            ):
                return True
        return False

    def _record(self, event: str, order_id: int | None) -> None:
        """Append an event entry to the rider's log.

        Args:
            event: Event name (spawn, accepted_order, arrived_at_merchant,
                delivered_to_customer).
            order_id: Related order identifier, or None.
        """
        self.log.append(
            {
                "event": event,
                "order_id": order_id,
                "tick": globalvar.get_value("current_tick", 0),
                "x": self.x,
                "y": self.y,
                "state": self.state,
            }
        )
