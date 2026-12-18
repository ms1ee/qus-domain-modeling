"""Grid-based path planning for riders."""

import math
from typing import List, Sequence, Tuple

from constants import CELL_SIZE

Point = Tuple[int, int]


class PathPlanner:
    """Plans axis-aligned routes on the street grid.

    Riders only move horizontally or vertically. When the start and goal share
    an x or y coordinate (the "directly above/below/beside" special case) the
    straight route is used. Otherwise the planner chooses between the two
    L-shaped routes, preferring the one whose segments run along street lines
    (coordinates that are multiples of ``CELL_SIZE``).

    Riders do not physically block each other in this simulation, so no
    inter-rider conflict resolution is required; stuck or inconsistent riders
    are repaired by ``Rider.recover()``.
    """

    @staticmethod
    def manhattan(a: Sequence[int], b: Sequence[int]) -> int:
        """Return the Manhattan distance between two points."""
        return abs(a[0] - b[0]) + abs(a[1] - b[1])

    @staticmethod
    def euclidean(a: Sequence[int], b: Sequence[int]) -> float:
        """Return the Euclidean distance between two points."""
        return math.hypot(a[0] - b[0], a[1] - b[1])

    @staticmethod
    def is_street_point(point: Sequence[int]) -> bool:
        """Return True if the point lies on a grid line (a street)."""
        x, y = point
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def _segment_on_street(a: Point, b: Point) -> bool:
        """Return True if an axis-aligned segment runs along a street line."""
        if a[1] == b[1]:
            return a[1] % CELL_SIZE == 0
        return a[0] % CELL_SIZE == 0

    @classmethod
    def _route_score(cls, start: Point, corner: Point, goal: Point) -> int:
        """Count the non-degenerate segments of a route that follow streets."""
        score = 0
        for p, q in ((start, corner), (corner, goal)):
            if p != q and cls._segment_on_street(p, q):
                score += 1
        return score

    @classmethod
    def plan(cls, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: Current (x, y) position.
            goal: Target (x, y) position.

        Returns:
            Waypoints after ``start`` ending at ``goal``. An empty list means
            the start is already at the goal.
        """
        start_pt = (int(start[0]), int(start[1]))
        goal_pt = (int(goal[0]), int(goal[1]))
        if start_pt == goal_pt:
            return []
        # Special case: directly above/below or beside the target.
        if start_pt[0] == goal_pt[0] or start_pt[1] == goal_pt[1]:
            return [goal_pt]
        corner_h = (goal_pt[0], start_pt[1])  # horizontal first
        corner_v = (start_pt[0], goal_pt[1])  # vertical first
        if cls._route_score(start_pt, corner_h, goal_pt) >= cls._route_score(
            start_pt, corner_v, goal_pt
        ):
            corner = corner_h
        else:
            corner = corner_v
        return [corner, goal_pt]

    @classmethod
    def full_route(cls, start: Sequence[int], stops: Sequence[Sequence[int]]) -> List[Point]:
        """Plan one continuous route visiting ``stops`` in the given order.

        Used for the multi-destination path (rider -> restaurant -> customer).

        Returns:
            Waypoints after ``start`` covering all stops.
        """
        waypoints: List[Point] = []
        current = (int(start[0]), int(start[1]))
        for stop in stops:
            segment = cls.plan(current, stop)
            waypoints.extend(segment)
            if segment:
                current = segment[-1]
        return waypoints

    @classmethod
    def route_length(cls, start: Sequence[int], waypoints: Sequence[Point]) -> int:
        """Return the total Manhattan length of a waypoint route."""
        total = 0
        current = start
        for point in waypoints:
            total += cls.manhattan(current, point)
            current = point
        return total

    @classmethod
    def advance(
        cls, pos: Sequence[int], waypoints: Sequence[Point], speed: int
    ) -> Tuple[Point, List[Point]]:
        """Move along ``waypoints`` by at most ``speed`` units.

        Args:
            pos: Current position.
            waypoints: Remaining waypoints (axis-aligned segments).
            speed: Distance budget for this tick.

        Returns:
            A tuple ``(new_position, remaining_waypoints)``.
        """
        x, y = int(pos[0]), int(pos[1])
        budget = int(speed)
        remaining = list(waypoints)
        while budget > 0 and remaining:
            tx, ty = remaining[0]
            dist = abs(tx - x) + abs(ty - y)
            if dist == 0:
                remaining.pop(0)
                continue
            if dist <= budget:
                x, y = tx, ty
                budget -= dist
                remaining.pop(0)
            else:
                if tx != x:
                    step = min(budget, abs(tx - x))
                    x += step if tx > x else -step
                else:
                    step = min(budget, abs(ty - y))
                    y += step if ty > y else -step
                budget = 0
        return (x, y), remaining
