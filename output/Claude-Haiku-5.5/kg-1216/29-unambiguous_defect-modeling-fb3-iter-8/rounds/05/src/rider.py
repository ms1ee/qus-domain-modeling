"""Rider model: state machine, movement and route following.

Rider states:
    0 (IDLE): available for new orders.
    1 (PICKING_UP): driving to the restaurant.
    2 (DELIVERING): driving to the customer.

Riders move along streets in axis-aligned steps. Each tick the rider
advances up to ``speed`` units along its planned route. A rider may stand
on a road point that is not an intersection (for example a grid cell
centre). Its first route legs step onto a street and then onto a bounding
intersection; after that, routes run between intersections.
"""

import logging
from typing import Any, Dict, List, Optional, Tuple

import globalvar
from order_model import (
    STATUS_ASSIGNED,
    STATUS_DELIVERING,
    STATUS_PICKING_UP,
)
from path_planner import CELL_SIZE, PathPlanner, Point

logger = logging.getLogger(__name__)

IDLE = 0
PICKING_UP = 1
DELIVERING = 2
STATE_NAMES = {IDLE: "idle", PICKING_UP: "picking up", DELIVERING: "delivering"}

# Reasonable default speed: a 100-unit street block takes 10 ticks.
DEFAULT_SPEED = 10
# Default spawn: the centre of grid cell (0, 0), a road point per the PRD.
DEFAULT_START: Point = (50, 50)
MAX_BLOCK_WAIT = 3

_planner = PathPlanner()


class Rider:
    """A delivery rider that moves on the street grid.

    Attributes:
        rider_id: Unique identifier.
        x: Current x coordinate.
        y: Current y coordinate.
        speed: Movement speed in units per tick.
        state: Current state (IDLE, PICKING_UP or DELIVERING).
        orders: Active orders; index 0 is the order being served.
        completed_orders: Orders delivered by this rider.
        special_case: True when the current route is a straight line.
        path: Remaining points on the current route.
        target: Current destination point, or None.
        wait_ticks: Consecutive ticks spent waiting for a blocked node.
        log: Status change records, each a dict with an "event" and
            "order_id" key plus tick and position details.
    """

    def __init__(
        self,
        rider_id: int,
        speed: int = DEFAULT_SPEED,
        start: Optional[Point] = None,
    ) -> None:
        """Create a rider on a road.

        Args:
            rider_id: Unique identifier issued by the system.
            speed: Movement speed in units per tick (positive).
            start: Optional starting road point. The grid cell centre
                (50, 50) is used when omitted.

        Raises:
            ValueError: If the speed is not positive or the start is not on
                a road.
        """
        if speed <= 0:
            raise ValueError("rider speed must be positive")
        if start is None:
            start = DEFAULT_START
        start = (int(start[0]), int(start[1]))
        if not PathPlanner.is_road(start):
            raise ValueError(f"start {start} is not on a road")

        self.rider_id = int(rider_id)
        self.x, self.y = start
        self.speed = int(speed)
        self.state = IDLE
        self.orders: List[Any] = []
        self.completed_orders: List[Any] = []
        self.special_case = False
        self.path: List[Point] = []
        self.target: Optional[Point] = None
        self.wait_ticks = 0
        self.log: List[Dict[str, Any]] = []
        self._record("spawn", None)

    @property
    def position(self) -> Point:
        """Current ``(x, y)`` position of the rider."""
        return (self.x, self.y)

    def state_name(self) -> str:
        """Return a human-readable name for the current state.

        Returns:
            "idle", "picking up", or "delivering".
        """
        return STATE_NAMES.get(self.state, "unknown")

    def move(self) -> None:
        """Advance the rider by one tick.

        Handles, in order: accepting the next assigned order when idle,
        moving along the current route, and processing arrivals at the
        restaurant or the customer. Zero-length legs are resolved within the
        same tick.
        """
        if self.state == IDLE:
            if not self.orders:
                return
            self._start_pickup(self.orders[0])

        if self.path:
            if self._is_blocked():
                self.wait_ticks += 1
                return
            self.wait_ticks = 0
            self._advance()

        while self.state != IDLE and not self.path:
            self._arrive()

    def recover(self) -> None:
        """Reset an inconsistent rider so that it can resume safely.

        Clears the route, returns the rider to idle and marks its active
        orders as assigned so that they are picked up again.
        """
        self.path = []
        self.target = None
        self.wait_ticks = 0
        self.special_case = False
        self.state = IDLE
        for order in self.orders:
            order.status = STATUS_ASSIGNED
        logger.warning("Rider %d recovered to idle state", self.rider_id)

    def to_dict(self) -> Dict[str, Any]:
        """Serialize the rider to a JSON-compatible dictionary.

        Returns:
            Dictionary describing the rider and its order ids.
        """
        return {
            "rider_id": self.rider_id,
            "x": self.x,
            "y": self.y,
            "speed": self.speed,
            "state": self.state,
            "special_case": self.special_case,
            "orders": [order.id for order in self.orders],
            "completed_orders": [order.id for order in self.completed_orders],
        }

    def _now(self) -> int:
        """Return the current simulated tick from the global store."""
        return int(globalvar.get_value("current_tick") or 0)

    def _record(self, event: str, order_id: Optional[int]) -> None:
        """Append a status change entry to the rider log.

        Args:
            event: Event name such as "accepted_order".
            order_id: Related order id, or None.
        """
        entry = {
            "tick": self._now(),
            "event": event,
            "order_id": order_id,
            "x": self.x,
            "y": self.y,
            "state": self.state,
        }
        self.log.append(entry)
        logger.debug(
            "rider %d tick %d: %s order=%s at (%d,%d)",
            self.rider_id, entry["tick"], event, order_id, self.x, self.y,
        )

    def _route_options(self) -> List[Tuple[List[Point], Point]]:
        """List the ways the rider can leave its position towards a street.

        Returns:
            List of ``(prefix, corner)`` pairs. ``prefix`` is the list of
            points to traverse (ending at ``corner``) before reaching the
            intersection ``corner``.
        """
        position = self.position
        if PathPlanner.is_intersection(position):
            return [([], position)]
        if position[0] % CELL_SIZE == 0 or position[1] % CELL_SIZE == 0:
            return [([corner], corner)
                    for corner in PathPlanner.road_endpoints(position)]
        options: List[Tuple[List[Point], Point]] = []
        for exit_point in PathPlanner.street_exits(position):
            for corner in PathPlanner.road_endpoints(exit_point):
                options.append(([exit_point, corner], corner))
        return options

    def _set_route(self, target: Point) -> None:
        """Plan a route from the current position to ``target``.

        The cheapest entry option (from the current position onto the street
        network) is chosen, followed by the shortest intersection route.
        An empty ``self.path`` means the rider is already at the target.

        Args:
            target: Destination intersection.
        """
        target = (int(target[0]), int(target[1]))
        self.target = target
        position = self.position

        best: Optional[Tuple[int, List[Point]]] = None
        for prefix, corner in self._route_options():
            planned = _planner.plan(corner, target)
            full = list(prefix) + planned[1:]
            cost = PathPlanner.path_length([position] + full)
            if best is None or cost < best[0]:
                best = (cost, full)

        self.path = best[1]
        self.special_case = PathPlanner.is_straight([position] + self.path)

    def _start_pickup(self, order: Any) -> None:
        """Transition from idle to picking up the given order.

        Args:
            order: The order at the head of the rider's order list.
        """
        self.state = PICKING_UP
        order.status = STATUS_PICKING_UP
        self._set_route(order.res_pos)
        self._record("accepted_order", order.id)

    def _advance(self) -> None:
        """Move up to ``speed`` units along the current route.

        Movement is strictly axis-aligned along street segments. Reached
        points are removed from the front of ``self.path``.
        """
        remaining = self.speed
        while remaining > 0 and self.path:
            nx, ny = self.path[0]
            dx = nx - self.x
            dy = ny - self.y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                self.path.pop(0)
                continue
            step = min(remaining, dist)
            if dx != 0:
                self.x += step if dx > 0 else -step
            else:
                self.y += step if dy > 0 else -step
            remaining -= step
            if (self.x, self.y) == (nx, ny):
                self.path.pop(0)

    def _is_blocked(self) -> bool:
        """Decide whether the next point is held by a parked rider.

        Path conflicts are resolved by waiting. A rider waits at most
        MAX_BLOCK_WAIT ticks, which prevents deadlock between riders.

        Returns:
            True if the rider should wait this tick.
        """
        if self.wait_ticks >= MAX_BLOCK_WAIT or not self.path:
            return False
        next_point = self.path[0]
        for other in globalvar.get_value("riders") or []:
            if other is self:
                continue
            if other.position == next_point and not other.path:
                return True
        return False

    def _arrive(self) -> None:
        """Handle arrival at the current target.

        At the restaurant the rider switches to delivering and routes to the
        customer. At the customer the order is completed, moved to the
        completed list, and the rider becomes idle.
        """
        order = self.orders[0]
        if self.state == PICKING_UP:
            self.state = DELIVERING
            order.status = STATUS_DELIVERING
            self._record("arrived_at_merchant", order.id)
            self._set_route(order.cus_pos)
        elif self.state == DELIVERING:
            order.complete(self._now())
            self.orders.pop(0)
            self.completed_orders.append(order)
            self.state = IDLE
            self.path = []
            self.target = None
            self.special_case = False
            self.wait_ticks = 0
            self._record("delivered_to_customer", order.id)
