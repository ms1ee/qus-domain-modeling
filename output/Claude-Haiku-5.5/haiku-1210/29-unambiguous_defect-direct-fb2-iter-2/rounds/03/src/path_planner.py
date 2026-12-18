"""Grid-based path planning and movement helpers.

Streets are the grid lines where an x or y coordinate is a multiple of
``CELL_SIZE``. Integer-hundred points (both coordinates multiples of the cell
size) are locations, so riders are spawned on interior mid-block road points
where exactly one coordinate lies on a grid line. Paths are built from
axis-aligned segments and prefer corners that lie on streets and are not
occupied by other riders, which helps avoid path conflicts and deadlocks.
"""

import random

from globalvar import CELL_SIZE, MAP_SIZE


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a (tuple[int, int]): First point (x, y).
        b (tuple[int, int]): Second point (x, y).

    Returns:
        int: |ax - bx| + |ay - by|.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def _leg_on_street(p, q):
    """Return 1 if the axis-aligned leg p->q lies on a street, else 0."""
    if p[0] == q[0]:
        return 1 if p[0] % CELL_SIZE == 0 else 0
    return 1 if p[1] % CELL_SIZE == 0 else 0


class PathPlanner:
    """Pathfinding logic for riders on the 800x800 grid map."""

    @staticmethod
    def is_on_street(x, y):
        """Return True if the point lies on a street (grid line).

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            bool: True when x or y is a multiple of the cell size.
        """
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def is_road_point(x, y):
        """Return True if the point is a pure road point (not a location).

        A road point lies on exactly one grid line; points where both
        coordinates are multiples of the cell size are locations.

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            bool: True for mid-block road points.
        """
        return (x % CELL_SIZE == 0) != (y % CELL_SIZE == 0)

    @staticmethod
    def random_road_point(occupied=()):
        """Pick a random interior road point, preferring unoccupied points.

        Border points of the map are excluded so riders never start on the
        edge of the 800x800 area.

        Args:
            occupied (iterable[tuple[int, int]]): Points to avoid if possible.

        Returns:
            tuple[int, int]: A road point (x, y).
        """
        step = CELL_SIZE // 2
        candidates = [
            (x, y)
            for x in range(step, MAP_SIZE, step)
            for y in range(step, MAP_SIZE, step)
            if PathPlanner.is_road_point(x, y)
        ]
        occupied_set = set(occupied)
        free = [p for p in candidates if p not in occupied_set] or candidates
        return random.choice(free)

    @staticmethod
    def plan(start, goal, occupied=()):
        """Compute the waypoints from ``start`` to ``goal``.

        Special cases:
            * identical points -> empty route;
            * same row or column (directly above/below/left/right of the
              target) -> single straight segment.

        Otherwise an L-shaped route with one right-angle turn is chosen. The
        corner that is not occupied by another rider and that uses more street
        segments is preferred.

        Args:
            start (tuple[int, int]): Current position.
            goal (tuple[int, int]): Destination.
            occupied (iterable[tuple[int, int]]): Points used by other riders.

        Returns:
            list[tuple[int, int]]: Waypoints to visit in order; the last
            element is ``goal`` (empty if already there).
        """
        sx, sy = start
        gx, gy = goal
        if (sx, sy) == (gx, gy):
            return []
        if sx == gx or sy == gy:
            return [(gx, gy)]

        occupied_set = set(occupied)
        options = [(gx, sy), (sx, gy)]  # horizontal-first, vertical-first
        best_corner = None
        best_key = None
        for index, corner in enumerate(options):
            streets = _leg_on_street(start, corner) + _leg_on_street(corner, goal)
            key = (corner not in occupied_set, streets, -index)
            if best_key is None or key > best_key:
                best_key = key
                best_corner = corner
        return [best_corner, (gx, gy)]

    @staticmethod
    def advance(position, waypoints, budget):
        """Move along waypoints using at most ``budget`` units.

        Args:
            position (tuple[int, int]): Current position.
            waypoints (list[tuple[int, int]]): Remaining waypoints.
            budget (int): Distance that can be travelled this tick.

        Returns:
            tuple: (new_position, remaining_waypoints, remaining_budget).
        """
        x, y = position
        remaining = list(waypoints)
        while remaining and budget > 0:
            tx, ty = remaining[0]
            distance = abs(tx - x) + abs(ty - y)
            if distance <= budget:
                x, y = tx, ty
                budget -= distance
                remaining.pop(0)
            else:
                if tx != x:
                    step = min(budget, abs(tx - x))
                    x += step if tx > x else -step
                else:
                    step = min(budget, abs(ty - y))
                    y += step if ty > y else -step
                budget = 0
        return (x, y), remaining, budget

    @staticmethod
    def polyline_length(points):
        """Return the total Manhattan length of a polyline.

        Args:
            points (list[tuple[int, int]]): Consecutive points.

        Returns:
            int: Sum of segment lengths.
        """
        return sum(manhattan(a, b) for a, b in zip(points, points[1:]))
