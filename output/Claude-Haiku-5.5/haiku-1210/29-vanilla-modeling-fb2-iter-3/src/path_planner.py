"""Grid-based path planning for riders.

The map is an 8x8 grid of 100x100 unit cells. Cell centres
(x = 50, 150, ...) are restaurant and customer locations; grid lines
(multiples of 100) are streets. Routes are axis-aligned (straight segments
and right-angle turns). A rider moves along one street segment per tick.
"""

from typing import List, Sequence, Tuple

import config

Point = Tuple[int, int]


def _snap_axis(value: int) -> int:
    """Snap one coordinate to the centre of its grid cell.

    Values are clamped to the map range first so that 800 maps to the
    last cell centre (750).

    Args:
        value: Raw coordinate.

    Returns:
        Centre coordinate of the containing cell.
    """
    clamped = max(0, min(int(value), config.MAP_SIZE - 1))
    return (clamped // config.CELL_SIZE) * config.CELL_SIZE + config.CELL_SIZE // 2


def to_cell_center(x: int, y: int) -> Point:
    """Convert raw coordinates to the centre point of their grid cell.

    Args:
        x: Raw x coordinate (0-800).
        y: Raw y coordinate (0-800).

    Returns:
        Tuple ``(center_x, center_y)``.
    """
    return _snap_axis(x), _snap_axis(y)


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan (street) distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _dedupe(points: Sequence[Point]) -> List[Point]:
    """Remove consecutive duplicate points and normalise to int tuples."""
    result: List[Point] = []
    for point in points:
        p = (int(point[0]), int(point[1]))
        if not result or result[-1] != p:
            result.append(p)
    return result


class Route:
    """An ordered list of waypoints with its total travelled distance.

    Attributes:
        waypoints: List of ``(x, y)`` tuples, first element is the start.
        total_distance: Sum of street (Manhattan) distances between waypoints.
    """

    def __init__(self, waypoints: Sequence[Point]) -> None:
        """Create a route from waypoints.

        Args:
            waypoints: Sequence of points; consecutive duplicates are removed.
        """
        self.waypoints: List[Point] = _dedupe(waypoints)
        if not self.waypoints:
            raise ValueError("A route needs at least one waypoint")
        self.total_distance: float = float(
            sum(manhattan(a, b) for a, b in zip(self.waypoints, self.waypoints[1:]))
        )

    def __len__(self) -> int:
        return len(self.waypoints)

    def __repr__(self) -> str:
        return f"Route(waypoints={self.waypoints}, total_distance={self.total_distance})"


class PathPlanner:
    """Computes street-following routes and advances riders along them.

    Attributes:
        grid_size: Number of cells per side (8).
        cell_size: Size of one cell in map units (100).
    """

    def __init__(self, grid_size: int = config.GRID_SIZE,
                 cell_size: int = config.CELL_SIZE) -> None:
        """Create a planner.

        Args:
            grid_size: Number of cells per side.
            cell_size: Cell size in map units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size

    def is_on_street(self, point: Point) -> bool:
        """Return True if the point lies on a street (grid line)."""
        return point[0] % self.cell_size == 0 or point[1] % self.cell_size == 0

    @staticmethod
    def is_directly_above_or_below(position: Point, target: Point) -> bool:
        """Special case: the target shares the rider's x and is above/below it."""
        return position[0] == target[0] and position[1] != target[1]

    def plan(self, start: Point, goal: Point) -> Route:
        """Plan a right-angle route from ``start`` to ``goal``.

        Straight routes are used when the points share an axis (special
        case, e.g. directly above or below). Otherwise the corner is chosen
        so that it lies on a street when possible.

        Args:
            start: Starting point.
            goal: Destination point.

        Returns:
            A :class:`Route` from start to goal.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start[0] == goal[0] or start[1] == goal[1]:
            waypoints = [start, goal]
        else:
            horizontal_corner = (goal[0], start[1])
            vertical_corner = (start[0], goal[1])
            if (self.is_on_street(vertical_corner)
                    and not self.is_on_street(horizontal_corner)):
                corner = vertical_corner
            else:
                corner = horizontal_corner
            waypoints = [start, corner, goal]
        return Route(waypoints)

    @staticmethod
    def step_along(position: Point, waypoints: Sequence[Point],
                   speed: int) -> Tuple[Point, List[Point]]:
        """Move up to ``speed`` units along the next street segment.

        A tick never carries movement across a corner: once a waypoint is
        reached the tick ends, so the rider moves along one straight
        street segment per tick.

        Args:
            position: Current ``(x, y)``.
            waypoints: Remaining waypoints; the first entry is the next target.
            speed: Maximum Manhattan distance travelled this tick.

        Returns:
            Tuple ``(new_position, remaining_waypoints)``.
        """
        x, y = int(position[0]), int(position[1])
        remaining = list(waypoints)
        budget = int(speed)
        while budget > 0 and remaining:
            tx, ty = remaining[0]
            dx = tx - x
            dy = ty - y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                remaining.pop(0)
                continue
            if dist <= budget:
                x, y = tx, ty
                remaining.pop(0)
                break
            step_x = min(budget, abs(dx))
            x += _sign(dx) * step_x
            budget -= step_x
            step_y = min(budget, abs(dy))
            y += _sign(dy) * step_y
            budget -= step_y
        return (x, y), remaining
