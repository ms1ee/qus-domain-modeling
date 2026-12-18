"""Grid-based path planning for riders on the 800x800 street map.

The map is divided into 8x8 cells of 100x100 units. Streets are the grid
lines (x or y is a multiple of 100). Restaurants and customers sit on
intersections, and riders always travel along streets.
"""

import math
from typing import List, Sequence, Tuple

Point = Tuple[int, int]

MAP_SIZE = 800
CELL_SIZE = 100
DEFAULT_SPEED = 20


class PathPlanner:
    """Stateless helper that computes rider movement and routes.

    Routing rules:
        * Movement is restricted to streets (grid lines).
        * A route is an L-shaped path: horizontal first, then vertical.
        * A rider that is off-street first moves onto the nearest
          horizontal street (special case handling).
        * Multi-destination routes can be ordered greedily to reduce distance.
    """

    @staticmethod
    def is_on_street(x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line)."""
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_intersection(x: int, y: int) -> bool:
        """Return True if the point is a street crossing."""
        return x % CELL_SIZE == 0 and y % CELL_SIZE == 0

    @staticmethod
    def nearest_street_coord(value: int) -> int:
        """Snap a single coordinate to the nearest grid line within the map.

        Args:
            value: Coordinate to snap.

        Returns:
            A multiple of 100 in the range 0..800.
        """
        snapped = int(round(value / CELL_SIZE)) * CELL_SIZE
        return min(max(snapped, 0), MAP_SIZE)

    @staticmethod
    def _step_axis(current: int, target: int, speed: int) -> int:
        """Move one coordinate toward ``target`` by at most ``speed`` units."""
        if current == target:
            return current
        delta = target - current
        if abs(delta) <= speed:
            return target
        return current + speed if delta > 0 else current - speed

    @staticmethod
    def next_position(x: int, y: int, tx: int, ty: int,
                      speed: int = DEFAULT_SPEED) -> Point:
        """Compute the position reached after one tick of movement.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance covered in one tick.

        Returns:
            The new (x, y) position. Never leaves the street network.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        if (x, y) == (tx, ty):
            return (x, y)

        # Special case: the rider is not on a horizontal street. Move
        # vertically onto the nearest horizontal street first.
        if y % CELL_SIZE != 0:
            snapped_y = PathPlanner.nearest_street_coord(y)
            return (x, PathPlanner._step_axis(y, snapped_y, speed))

        # Horizontal movement along the current horizontal street.
        if x != tx:
            return (PathPlanner._step_axis(x, tx, speed), y)

        # Directly above or below the target: vertical movement only.
        return (x, PathPlanner._step_axis(y, ty, speed))

    @staticmethod
    def plan_route(start: Point, targets: Sequence[Point]) -> List[Point]:
        """Build the key points of a street-following route.

        Each leg is horizontal first, then vertical, matching the movement
        rule of :meth:`next_position`.

        Args:
            start: Starting point.
            targets: Ordered destinations.

        Returns:
            List of key points beginning with ``start``.
        """
        points: List[Point] = [tuple(start)]
        current = tuple(start)
        for target in targets:
            target = tuple(target)
            if target == current:
                continue
            corner = (target[0], current[1])
            if corner != current and corner != target:
                points.append(corner)
            points.append(target)
            current = target
        return points

    @staticmethod
    def route_length(points: Sequence[Point]) -> int:
        """Return the total Manhattan length of a list of key points."""
        total = 0
        for (ax, ay), (bx, by) in zip(points, points[1:]):
            total += abs(ax - bx) + abs(ay - by)
        return total

    @staticmethod
    def estimate_ticks(length: int, speed: int = DEFAULT_SPEED) -> int:
        """Return the number of ticks needed to cover ``length`` units."""
        if length <= 0:
            return 0
        if speed <= 0:
            raise ValueError("speed must be positive")
        return int(math.ceil(length / speed))

    @staticmethod
    def optimize_targets(start: Point, targets: Sequence[Point]) -> List[Point]:
        """Order multiple destinations greedily by nearest neighbour.

        Args:
            start: Starting point.
            targets: Unordered destinations.

        Returns:
            Destinations in the visiting order chosen by the heuristic.
        """
        remaining = [tuple(t) for t in targets]
        ordered: List[Point] = []
        current = tuple(start)
        while remaining:
            nearest = min(
                remaining,
                key=lambda p: abs(p[0] - current[0]) + abs(p[1] - current[1]),
            )
            ordered.append(nearest)
            remaining.remove(nearest)
            current = nearest
        return ordered
