"""Grid-based path planning for riders on the 800x800 street map.

The map is divided into 100x100 unit cells. Streets are the grid lines, i.e.
points whose x or y coordinate is a multiple of 100. Riders always travel
along streets using horizontal and vertical segments with right-angle turns.
"""

from typing import Iterable, List, Optional, Tuple

Point = Tuple[int, int]

GRID_CELL_SIZE = 100
MAP_SIZE = 800


def manhattan_distance(a: Point, b: Point) -> int:
    """Return the Manhattan (L1) distance between two points.

    Args:
        a: First point as (x, y).
        b: Second point as (x, y).

    Returns:
        The sum of absolute coordinate differences.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Plans and advances rider movement along the street grid.

    Special cases handled:
        * Target directly above/below or left/right of the rider: a straight
          single-segment route is used.
        * Otherwise two candidate right-angle routes exist. The planner prefers
          the horizontal-first route, but switches to the vertical-first route
          when the horizontal corner is occupied by another rider, which
          reduces path conflicts.
    """

    def __init__(self, cell_size: int = GRID_CELL_SIZE, map_size: int = MAP_SIZE) -> None:
        """Create a planner for a grid of the given cell size and map size.

        Args:
            cell_size: Size of one grid cell in units.
            map_size: Width and height of the map in units.
        """
        self.cell_size = cell_size
        self.map_size = map_size

    def is_on_street(self, point: Point) -> bool:
        """Return True if the point lies on a street (grid line).

        Args:
            point: Coordinates (x, y).
        """
        x, y = point
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, point: Point) -> bool:
        """Return True if the point is a street intersection.

        Args:
            point: Coordinates (x, y).
        """
        x, y = point
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def is_special_case(self, start: Point, goal: Point) -> bool:
        """Return True if start and goal share a row or column (straight route).

        Args:
            start: Current position.
            goal: Target position.
        """
        return start != goal and (start[0] == goal[0] or start[1] == goal[1])

    def plan(
        self,
        start: Point,
        goal: Point,
        avoid: Optional[Iterable[Point]] = None,
    ) -> List[Point]:
        """Compute the list of waypoints from ``start`` to ``goal``.

        The start point itself is not included in the result. The final
        element is always ``goal`` (unless start equals goal, which yields an
        empty list).

        Args:
            start: Current rider position.
            goal: Destination coordinates.
            avoid: Corner points currently occupied by other riders. Used to
                choose an alternative right-angle route when possible.

        Returns:
            Ordered list of waypoints to visit.
        """
        sx, sy = start
        gx, gy = goal
        if start == goal:
            return []

        if sx == gx or sy == gy:
            waypoints = [goal]
        else:
            avoid_set = set(avoid or ())
            horizontal_corner = (gx, sy)
            vertical_corner = (sx, gy)
            if horizontal_corner in avoid_set and vertical_corner not in avoid_set:
                waypoints = [vertical_corner, goal]
            else:
                waypoints = [horizontal_corner, goal]

        cleaned: List[Point] = []
        previous = start
        for point in waypoints:
            if point != previous:
                cleaned.append(point)
                previous = point
        return cleaned

    def advance(
        self,
        position: Point,
        path: List[Point],
        speed: int,
    ) -> Tuple[Point, List[Point], int]:
        """Move along ``path`` by up to ``speed`` units.

        Args:
            position: Current (x, y) position.
            path: Remaining waypoints to visit.
            speed: Maximum distance (units) that may be covered this tick.

        Returns:
            A tuple ``(new_position, remaining_path, distance_moved)``.
        """
        pos = position
        remaining = list(path)
        budget = speed
        moved = 0

        while budget > 0 and remaining:
            target = remaining[0]
            if pos == target:
                remaining.pop(0)
                continue

            distance = manhattan_distance(pos, target)
            if distance <= budget:
                pos = target
                remaining.pop(0)
                budget -= distance
                moved += distance
                continue

            step = budget
            if pos[1] == target[1]:
                direction = 1 if target[0] > pos[0] else -1
                pos = (pos[0] + direction * step, pos[1])
            else:
                direction = 1 if target[1] > pos[1] else -1
                pos = (pos[0], pos[1] + direction * step)
            moved += step
            budget = 0

        return pos, remaining, moved
