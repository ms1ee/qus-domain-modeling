"""Grid-based path planning for riders.

The planner prefers street movement: a rider first travels horizontally along
its current street and then vertically to reach the target. Riders directly
above or below a target move in a straight line (special case).
"""

import logging
import math
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

import grid

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


@dataclass
class Route:
    """A planned route made of right-angle waypoints.

    Attributes:
        waypoints: Ordered list of corner points, starting at the origin.
        total_distance: Total Manhattan length of the route in units.
        estimated_ticks: Estimated number of ticks needed at the given speed.
    """

    waypoints: List[Point] = field(default_factory=list)
    total_distance: float = 0.0
    estimated_ticks: int = 0


class PathPlanner:
    """Computes street-following routes on the 8x8 grid."""

    def __init__(self) -> None:
        """Create a planner bound to the standard 8x8 grid."""
        self.grid_size = grid.GRID_SIZE
        self.cell_size = grid.CELL_SIZE

    @staticmethod
    def is_street(x: int, y: int) -> bool:
        """Return ``True`` when ``(x, y)`` lies on a street.

        Args:
            x: Horizontal coordinate.
            y: Vertical coordinate.
        """
        return grid.is_street(x, y)

    @staticmethod
    def next_step(x: int, y: int, tx: int, ty: int, speed: int) -> Tuple[int, int, bool]:
        """Advance a position toward a target by up to ``speed`` units.

        Horizontal movement is performed first along the current street, then
        vertical movement. Movement stops exactly on the target.

        Args:
            x: Current horizontal position.
            y: Current vertical position.
            tx: Target horizontal position.
            ty: Target vertical position.
            speed: Maximum units to move in this tick.

        Returns:
            Tuple ``(new_x, new_y, special_case)`` where ``special_case`` is
            ``True`` when the target is directly above or below the start.
        """
        special_case = x == tx and y != ty
        remaining = max(int(speed), 0)
        while remaining > 0 and (x, y) != (tx, ty):
            if x != tx:
                step = min(remaining, abs(tx - x))
                x += step if tx > x else -step
                remaining -= step
            else:
                step = min(remaining, abs(ty - y))
                y += step if ty > y else -step
                remaining -= step
        return x, y, special_case

    def plan_route(self, start: Point, targets: Sequence[Point], speed: int = 100) -> Route:
        """Plan a multi-destination route starting at ``start``.

        Args:
            start: Origin point (map units).
            targets: Ordered destinations, e.g. restaurant then customer.
            speed: Rider speed in units per tick, used for the ETA.

        Returns:
            A ``Route`` with corner waypoints, total distance and ETA.
        """
        waypoints: List[Point] = [start]
        current = start
        for target in targets:
            current = self._append_leg(waypoints, current, target)
        total = 0.0
        for a, b in zip(waypoints, waypoints[1:]):
            total += grid.manhattan(a, b)
        ticks = int(math.ceil(total / speed)) if speed > 0 else 0
        return Route(waypoints=waypoints, total_distance=float(total), estimated_ticks=ticks)

    @staticmethod
    def _append_leg(waypoints: List[Point], current: Point, target: Point) -> Point:
        """Append the right-angle corner and target of one leg.

        Args:
            waypoints: Waypoint list being built (modified in place).
            current: Point the leg starts from.
            target: Point the leg ends at.

        Returns:
            The end point of the leg (``target``).
        """
        tx, ty = target
        point = current
        if point[0] != tx:
            point = (tx, point[1])
            waypoints.append(point)
        if point[1] != ty:
            waypoints.append((tx, ty))
        return target
