"""Rider model: state machine, movement and order execution.

Rider states:
    0 (idle)        - no active order
    1 (picking up)  - driving to the restaurant
    2 (delivering)  - driving to the customer

Riders are spawned on an interior street intersection, move only along
streets, and advance by ``speed`` distance units per tick. An order is
assigned by appending it to ``rider.orders``; the rider accepts it on its next
tick. Orders are served sequentially, and the route from restaurant to
customer is planned as one continuous path.

When a rider is directed to a restaurant/customer cell center, it drives to
the street access node of that cell and then continues to the exact center.

Log entries (``rider.log``) are dicts with keys "event", "order_id", "time",
"rider_id", "location" and "state". Events: "spawn", "accepted_order",
"arrived_at_merchant", "delivered_to_customer".
"""

import logging
import random
from typing import List, Optional

import globalvar
from grid import CELL_HALF, CELL_SIZE, MAP_SIZE, Point, access_node, is_intersection
from path_planner import PathPlanner

logger = logging.getLogger("dispatch.rider")

STATE_IDLE = 0
STATE_PICKING_UP = 1
STATE_DELIVERING = 2
STATE_NAMES = {
    STATE_IDLE: "idle",
    STATE_PICKING_UP: "picking up",
    STATE_DELIVERING: "delivering",
}

DEFAULT_SPEED = 6
MAX_BLOCK_WAIT = 2
MAX_TRANSITIONS_PER_TICK = 10
MAX_LOG_ENTRIES = 5000


def _is_cell_center(point: Point) -> bool:
    """Return True if ``point`` is a restaurant/customer cell center."""
    return point[0] % CELL_SIZE == CELL_HALF and point[1] % CELL_SIZE == CELL_HALF


def _spawn_points() -> List[Point]:
    """Return interior street intersections (both coordinates 100-700)."""
    return [(x, y)
            for x in range(CELL_SIZE, MAP_SIZE, CELL_SIZE)
            for y in range(CELL_SIZE, MAP_SIZE, CELL_SIZE)]


class Rider:
    """A delivery rider moving over the street grid.

    Attributes:
        rider_id: Unique identifier.
        x, y: Current position.
        speed: Distance units travelled per tick.
        state: 0 idle, 1 picking up, 2 delivering.
        orders: Assigned orders; ``orders[0]`` is the one being served.
        special_case: True while the rider is aligned with its target
            (directly above/below or beside it).
        path: Remaining waypoints on the current leg.
        total_distance: Total distance travelled.
        log: Status-change history.
    """

    def __init__(self, rider_id: int) -> None:
        """Create a rider on an interior street intersection.

        Args:
            rider_id: Unique identifier assigned by the system manager.
        """
        self.rider_id = int(rider_id)
        self.x, self.y = random.choice(_spawn_points())
        self.speed = DEFAULT_SPEED
        self.state = STATE_IDLE
        self.orders: List = []
        self.special_case = False
        self.path: List[Point] = []
        self.total_distance = 0
        self.log: List[dict] = []
        self._planner = PathPlanner()
        self._goal: Optional[Point] = None
        self._block_wait = 0
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position."""
        return (self.x, self.y)

    @property
    def location(self) -> Point:
        """Alias of :attr:`position`."""
        return (self.x, self.y)

    def move(self) -> None:
        """Advance the rider by one tick.

        Accepts newly assigned orders, drives along the planned route,
        performs pickup and delivery transitions and logs each event.
        """
        budget = self.speed
        for _ in range(MAX_TRANSITIONS_PER_TICK):
            if not self.orders:
                self._reset_idle()
                return
            order = self.orders[0]
            if self.state == STATE_IDLE:
                self._accept(order)
            if self.path:
                if self._must_wait():
                    return
                budget = self._advance(budget)
                if self.path:
                    return
            self._on_arrival(order)
        logger.warning("Rider %s exceeded transition limit in one tick",
                       self.rider_id)

    def recover(self) -> None:
        """Reset the rider to a consistent idle state after an error."""
        logger.warning("Recovering rider %s to idle state", self.rider_id)
        self._reset_idle()

    def _accept(self, order) -> None:
        """Accept an order: start the pickup leg toward the restaurant."""
        self.state = STATE_PICKING_UP
        order.status = "picking_up"
        self._plan_to(order.restaurant_node)
        self._record("accepted_order", order.id)

    def _on_arrival(self, order) -> None:
        """Handle reaching the current leg target."""
        if self.state == STATE_PICKING_UP:
            self.state = STATE_DELIVERING
            order.status = "delivering"
            self._record("arrived_at_merchant", order.id)
            self._plan_to(order.customer_node)
        elif self.state == STATE_DELIVERING:
            self._record("delivered_to_customer", order.id)
            self.orders.pop(0)
            order.mark_completed()
            self._reset_idle()

    def _plan_to(self, goal: Point) -> None:
        """Compute the route from the current position to ``goal``.

        ``goal`` may be a street intersection or a restaurant/customer cell
        center. Cell centers are reached by driving to the cell's access node
        and then continuing to the exact center.
        """
        target = (int(goal[0]), int(goal[1]))
        node = target if is_intersection(*target) else access_node(target)
        self._goal = node
        self._block_wait = 0
        if is_intersection(self.x, self.y):
            route = self._planner.plan(self.position, node)
        elif _is_cell_center(self.position):
            entry = access_node(self.position)
            route = [entry] + self._planner.plan(entry, node)[1:]
        else:
            route = self._route_from_street(node)
        self.path = route[1:] if route and route[0] == self.position else route
        if target != node:
            self.path.append(target)
        self.special_case = self.x == target[0] or self.y == target[1]

    def _route_from_street(self, goal: Point) -> List[Point]:
        """Plan a route for a rider located between two intersections.

        Returns:
            Path starting with the chosen street endpoint.
        """
        if self.x % CELL_SIZE == 0:
            base = self.y // CELL_SIZE * CELL_SIZE
            endpoints = [(self.x, base), (self.x, base + CELL_SIZE)]
        else:
            base = self.x // CELL_SIZE * CELL_SIZE
            endpoints = [(base, self.y), (base + CELL_SIZE, self.y)]
        best_route = None
        best_cost = None
        for end in endpoints:
            try:
                route = self._planner.plan(end, goal)
            except ValueError:
                continue
            cost = (abs(self.x - end[0]) + abs(self.y - end[1])
                    + sum(abs(a[0] - b[0]) + abs(a[1] - b[1])
                          for a, b in zip(route, route[1:])))
            if best_cost is None or cost < best_cost:
                best_cost = cost
                best_route = route
        if best_route is None:
            raise ValueError(f"no route from ({self.x}, {self.y}) to {goal}")
        return best_route

    def _advance(self, budget: int) -> int:
        """Spend ``budget`` distance units moving along the current path.

        Movement happens one axis at a time, so waypoints need not be
        axis-aligned with the current position.

        Returns:
            Budget left over after movement.
        """
        while budget > 0 and self.path:
            target_x, target_y = self.path[0]
            dx = target_x - self.x
            dy = target_y - self.y
            distance = abs(dx) + abs(dy)
            if distance == 0:
                self.path.pop(0)
                continue
            step = min(budget, distance)
            if dx:
                self.x += step if dx > 0 else -step
            else:
                self.y += step if dy > 0 else -step
            self.total_distance += step
            budget -= step
            if (self.x, self.y) == (target_x, target_y):
                self.path.pop(0)
        return budget

    def _must_wait(self) -> bool:
        """Deadlock avoidance for head-on meetings on a street.

        If another rider is about to step onto our node while we are about to
        step onto its node, one of us waits. After ``MAX_BLOCK_WAIT`` ticks the
        rider re-plans around the occupied intersections.

        Returns:
            True if the rider must hold position this tick.
        """
        if not self.path or not is_intersection(self.x, self.y):
            return False
        next_node = self.path[0]
        peers = [r for r in (globalvar.get_value("riders", []) or [])
                 if r is not self]
        head_on = any(r.position == next_node and r.path
                      and r.path[0] == self.position for r in peers)
        if not head_on:
            self._block_wait = 0
            return False
        self._block_wait += 1
        if self._block_wait <= MAX_BLOCK_WAIT:
            return True
        avoid = {r.position for r in peers}
        try:
            self.path = self._planner.plan(self.position, self._goal,
                                           avoid)[1:]
        except ValueError:
            return True
        self._block_wait = 0
        logger.info("Rider %s re-planned to avoid congestion", self.rider_id)
        return False

    def _reset_idle(self) -> None:
        """Return the rider to the idle state and clear route data."""
        self.state = STATE_IDLE
        self.path = []
        self._goal = None
        self.special_case = False
        self._block_wait = 0

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status-change entry to the rider log."""
        self.log.append({
            "time": globalvar.get_value("tick", 0),
            "event": event,
            "order_id": order_id,
            "rider_id": self.rider_id,
            "location": (self.x, self.y),
            "state": self.state,
        })
        if len(self.log) > MAX_LOG_ENTRIES:
            del self.log[:len(self.log) - MAX_LOG_ENTRIES]
