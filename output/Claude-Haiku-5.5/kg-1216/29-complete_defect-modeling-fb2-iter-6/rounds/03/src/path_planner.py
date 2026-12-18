"""Grid-based path planning with street preference and special cases."""

from typing import List, Sequence, Tuple

from grid_map import GridMap

Point = Tuple[int, int]


class PathPlanner:
    """Computes axis-aligned waypoint routes on the grid.

    Routes consist of at most two right-angle segments. Between the two
    possible L-shaped routes the planner prefers the one whose segments run
    along streets (grid lines). Points that are directly above/below or
    beside each other use a straight segment (special case).
    """

    def __init__(self, grid_map: GridMap) -> None:
        """Bind the planner to a grid map.

        Args:
            grid_map: The map describing streets and cell geometry.
        """
        self.grid = grid_map

    @staticmethod
    def is_aligned(start: Point, goal: Point) -> bool:
        """Return True if start and goal share an x or y coordinate.

        This is the special case where the target is directly above, below,
        left or right of the start point and a straight move is used.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    def plan(self, start: Point, goal: Point) -> List[Point]:
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: Current ``(x, y)`` position.
            goal: Destination ``(x, y)`` position.

        Returns:
            Ordered waypoints excluding ``start`` and ending with ``goal``.
            An empty list means that ``start`` already equals ``goal``.

        Raises:
            ValueError: If either point lies outside the map.
        """
        for point in (start, goal):
            if not self.grid.is_valid_coordinate(point[0], point[1]):
                raise ValueError(f"coordinate out of range: {point}")
        if start == goal:
            return []
        if self.is_aligned(start, goal):
            return [goal]
        # Option A: horizontal first, then vertical.
        route_a = [(goal[0], start[1]), goal]
        # Option B: vertical first, then horizontal.
        route_b = [(start[0], goal[1]), goal]
        if self._street_score(start, route_b) > self._street_score(start, route_a):
            return route_b
        return route_a

    def _street_score(self, start: Point, waypoints: Sequence[Point]) -> int:
        """Count axis-aligned segments of a route that lie on streets."""
        score = 0
        previous = start
        for point in waypoints:
            if point == previous:
                continue
            if previous[1] == point[1]:
                if self.grid.is_street_y(previous[1]):
                    score += 1
            elif previous[0] == point[0]:
                if self.grid.is_street_x(previous[0]):
                    score += 1
            previous = point
        return score
