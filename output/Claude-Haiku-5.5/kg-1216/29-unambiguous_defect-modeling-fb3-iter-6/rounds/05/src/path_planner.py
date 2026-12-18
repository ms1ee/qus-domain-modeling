"""Grid-based path planning that prefers movement along streets."""

import random
from typing import List, Sequence, Tuple

from grid_map import GridMap

Point = Tuple[int, int]


class PathPlanner:
    """Computes right-angle, street-following routes on the 8x8 grid.

    Routes consist of unit-step points (excluding the start point, including
    the goal point). Movement is always horizontal or vertical. Routes travel
    along street lines (coordinates that are multiples of the cell size).
    """

    def __init__(self, grid_size: int = 8, cell_size: int = 100) -> None:
        """Create a planner for a square grid.

        Args:
            grid_size: Number of cells per side.
            cell_size: Size of one cell in units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.grid = GridMap(map_size=grid_size * cell_size, cell_size=cell_size)

    def snap_to_street(self, point: Sequence[int]) -> Point:
        """Clamp a point into the map and move it onto a street if needed.

        Args:
            point: Raw (x, y) coordinate.

        Returns:
            A point where at least one coordinate lies on a street line.
        """
        x = self.grid.clamp(point[0])
        y = self.grid.clamp(point[1])
        if not (self.grid.is_street_coordinate(x) or self.grid.is_street_coordinate(y)):
            y = self.grid.nearest_street_line(y)
        return (x, y)

    def is_on_street(self, point: Sequence[int]) -> bool:
        """Return True if the point lies on any street line."""
        x, y = point
        return self.grid.is_street_coordinate(x) or self.grid.is_street_coordinate(y)

    def is_straight_line(self, start: Sequence[int], goal: Sequence[int]) -> bool:
        """Return True when start and goal share an x or y coordinate.

        This is the special case where the rider is directly above or below
        (or beside) the target and moves in a single straight line.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    def plan_path(self, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Plan a right-angle street route from start to goal.

        Two L-shaped candidates are tried; the one whose segments both lie on
        streets is used. Points along the route are returned one unit apart.

        Args:
            start: Starting (x, y) coordinate.
            goal: Destination (x, y) coordinate.

        Returns:
            List of unit-step points from (exclusive) start to (inclusive) goal.
        """
        s = self.snap_to_street(start)
        g = self.snap_to_street(goal)
        candidates = [(g[0], s[1]), (s[0], g[1])]
        corner = candidates[0]
        for candidate in candidates:
            if self._segment_on_street(s, candidate) and self._segment_on_street(candidate, g):
                corner = candidate
                break
        return self._line_points(s, corner) + self._line_points(corner, g)

    def plan_multi_destination(self, start: Sequence[int], stops: Sequence[Sequence[int]]) -> List[Point]:
        """Plan one continuous route through several destinations in order.

        Args:
            start: Starting coordinate.
            stops: Ordered list of destination coordinates.

        Returns:
            Concatenated unit-step route through all stops.
        """
        path: List[Point] = []
        current: Point = self.snap_to_street(start)
        for stop in stops:
            path.extend(self.plan_path(current, stop))
            current = self.snap_to_street(stop)
        return path

    def random_intersection(self) -> Point:
        """Return a random street intersection on the map."""
        lines = self.grid.grid_dimension
        return (random.randint(0, lines) * self.cell_size, random.randint(0, lines) * self.cell_size)

    def random_road_point(self) -> Point:
        """Return a random interior point on a road that is not a location.

        Per the PRD, points at integer hundreds in both coordinates are
        restaurant/customer locations, so riders are placed mid-block on an
        interior street: one coordinate is an interior street line (100..700)
        and the other lies strictly between two intersections, away from the
        map edges.

        Returns:
            An (x, y) integer point on an interior street, not at an intersection.
        """
        lines = self.grid.grid_dimension
        street = random.randint(1, lines - 1) * self.cell_size
        offset = random.randint(1, self.cell_size - 1)
        along = random.randint(0, lines - 1) * self.cell_size + offset
        if random.random() < 0.5:
            return (street, along)
        return (along, street)

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    def _segment_on_street(self, a: Point, b: Point) -> bool:
        """Return True if an axis-aligned segment runs along a street."""
        if a == b:
            return True
        if a[1] == b[1]:
            return self.grid.is_street_coordinate(a[1])
        if a[0] == b[0]:
            return self.grid.is_street_coordinate(a[0])
        return False

    @staticmethod
    def _line_points(a: Point, b: Point) -> List[Point]:
        """Generate unit-step points from a (exclusive) to b (inclusive).

        Raises:
            ValueError: If the segment is not axis-aligned.
        """
        if a == b:
            return []
        if a[1] == b[1]:
            step = 1 if b[0] > a[0] else -1
            return [(x, a[1]) for x in range(a[0] + step, b[0] + step, step)]
        if a[0] == b[0]:
            step = 1 if b[1] > a[1] else -1
            return [(a[0], y) for y in range(a[1] + step, b[1] + step, step)]
        raise ValueError("Path segments must be axis-aligned.")
