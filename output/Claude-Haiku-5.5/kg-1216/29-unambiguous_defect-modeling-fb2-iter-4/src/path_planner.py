"""Grid-based path planning for the 8x8 street map.

Coordinates range over 0..800. Points where both coordinates are multiples
of 100 are intersections (restaurant/customer locations and road junctions).
Points where exactly one coordinate is a multiple of 100 lie on a street.
Points where neither coordinate is a multiple of 100 lie inside a city block;
a rider there first steps onto the nearest street. Riders always travel along
streets, turning only at intersections.
"""

import logging
import math
from dataclasses import dataclass, field
from typing import List, Sequence, Tuple

import config

logger = logging.getLogger(__name__)

Point = Tuple[int, int]


@dataclass
class Route:
    """A planned route expressed as corner waypoints.

    Attributes:
        waypoints: Ordered list of (x, y) points, including corners.
        total_distance: Total Manhattan length of the route.
        estimated_time: Ticks needed to traverse the route at the given speed.
    """

    waypoints: List[Point] = field(default_factory=list)
    total_distance: float = 0.0
    estimated_time: int = 0


class PathPlanner:
    """Computes street-following routes and single-tick movement steps."""

    @staticmethod
    def clamp(value: int) -> int:
        """Clamp a coordinate into the valid map range.

        Args:
            value: Coordinate value.

        Returns:
            The coordinate limited to ``[MIN_COORD, MAX_COORD]``.
        """
        return max(config.MIN_COORD, min(config.MAX_COORD, int(value)))

    @classmethod
    def snap_to_node(cls, value: int) -> int:
        """Snap a coordinate to the nearest multiple of the cell size.

        Args:
            value: Raw coordinate.

        Returns:
            The nearest grid line coordinate within the map bounds.
        """
        cell = config.CELL_SIZE
        snapped = ((int(value) + cell // 2) // cell) * cell
        return cls.clamp(snapped)

    @staticmethod
    def is_road(x: int, y: int) -> bool:
        """Return True if the point lies on a street."""
        return x % config.CELL_SIZE == 0 or y % config.CELL_SIZE == 0

    @staticmethod
    def is_location(x: int, y: int) -> bool:
        """Return True if the point is an intersection (location node)."""
        return x % config.CELL_SIZE == 0 and y % config.CELL_SIZE == 0

    @staticmethod
    def manhattan(a: Point, b: Point) -> float:
        """Return the Manhattan distance between two points as a float."""
        return float(abs(a[0] - b[0]) + abs(a[1] - b[1]))

    @classmethod
    def plan_route(cls, points: Sequence[Point], speed: int = 1) -> Route:
        """Build a street-following route through an ordered list of points.

        Consecutive points that are not aligned are connected with a right
        angle turn at ``(next_x, prev_y)``, so the route always follows streets
        when its points are intersections.

        Args:
            points: Ordered points to visit, e.g. rider -> restaurant -> customer.
            speed: Movement speed in units per tick, used for time estimation.

        Returns:
            A Route with corner waypoints, total distance and estimated time.

        Raises:
            ValueError: If no points are given or speed is not positive.
        """
        if not points:
            raise ValueError("At least one point is required to plan a route.")
        if speed <= 0:
            raise ValueError("Speed must be positive.")
        pts = [(int(px), int(py)) for px, py in points]
        waypoints: List[Point] = [pts[0]]
        for target in pts[1:]:
            current = waypoints[-1]
            if current[0] != target[0] and current[1] != target[1]:
                waypoints.append((target[0], current[1]))
            if waypoints[-1] != target:
                waypoints.append(target)
        total = 0.0
        for a, b in zip(waypoints, waypoints[1:]):
            total += cls.manhattan(a, b)
        estimated = int(math.ceil(total / speed))
        return Route(waypoints=waypoints, total_distance=total, estimated_time=estimated)

    @classmethod
    def next_position(cls, x: int, y: int, tx: int, ty: int, speed: int) -> Point:
        """Compute the position after one tick of movement toward a target.

        Movement rules:
            * Inside a city block (neither coordinate on a grid line), step
              along x to the nearest grid line in the direction of the target.
            * At an intersection, move horizontally toward the target first,
              then vertically.
            * On a vertical street mid-block, continue along the street toward
              the target (or toward the next intersection if the target lies on
              another column).
            * On a horizontal street mid-block, symmetric rules apply.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance to travel in this tick.

        Returns:
            The new (x, y) position.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("Speed must be positive.")
        if (x, y) == (tx, ty):
            return x, y

        on_v_street = x % config.CELL_SIZE == 0
        on_h_street = y % config.CELL_SIZE == 0

        if not on_v_street and not on_h_street:
            # Rider is inside a block: reach the nearest street in the
            # direction of the target, moving along x first.
            dest_x = cls._next_node(x, tx)
            return cls._move_toward(x, dest_x, speed), y

        if on_v_street and on_h_street:
            if x != tx:
                return cls._move_toward(x, tx, speed), y
            return x, cls._move_toward(y, ty, speed)
        if on_v_street:
            dest_y = ty if x == tx else cls._next_node(y, ty)
            return x, cls._move_toward(y, dest_y, speed)
        dest_x = tx if y == ty else cls._next_node(x, tx)
        return cls._move_toward(x, dest_x, speed), y

    @classmethod
    def _next_node(cls, current: int, target: int) -> int:
        """Return the nearest grid line coordinate in the direction of target."""
        cell = config.CELL_SIZE
        if target > current:
            node = -(-current // cell) * cell  # ceiling
        else:
            node = (current // cell) * cell  # floor
        return cls.clamp(node)

    @staticmethod
    def _move_toward(current: int, dest: int, speed: int) -> int:
        """Move a single coordinate toward ``dest`` by at most ``speed``."""
        if dest > current:
            return min(current + speed, dest)
        if dest < current:
            return max(current - speed, dest)
        return current
