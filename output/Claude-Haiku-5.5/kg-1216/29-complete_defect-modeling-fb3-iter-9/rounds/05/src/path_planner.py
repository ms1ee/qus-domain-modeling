"""Grid-based path planning with street priority and special cases.

Routes are sequences of axis-aligned segments. Every route is made of at
most two straight segments joined by a right-angle turn. When several
corners are possible, the planner prefers the corner whose segments run
along streets. Riders never block one another (they may share cells), so
movement cannot deadlock; the planner therefore only needs to be
deterministic.
"""

import math
from typing import List, Optional, Tuple

from grid_map import GridMap, cell_index, is_street_col, is_street_row, manhattan

Point = Tuple[int, int]


class Route:
    """A planned route from a start point to a goal point.

    Attributes:
        waypoints: Points visited after the start, last one is the goal.
        total_distance: Manhattan length of the route in units.
        estimated_time: Ticks needed at the planned speed.
        special_case: True when start and goal are aligned on the same
            vertical or horizontal line (directly above/below or beside).
    """

    def __init__(
        self,
        waypoints: Optional[List[Point]] = None,
        total_distance: float = 0.0,
        estimated_time: int = 0,
        special_case: bool = False,
    ) -> None:
        """Store the route data."""
        self.waypoints: List[Point] = list(waypoints or [])
        self.total_distance = float(total_distance)
        self.estimated_time = int(estimated_time)
        self.special_case = bool(special_case)

    def __repr__(self) -> str:
        return (
            f"Route(waypoints={self.waypoints}, distance={self.total_distance}, "
            f"time={self.estimated_time}, special_case={self.special_case})"
        )


class PathPlanner:
    """Plans right-angle routes on the street grid."""

    def __init__(
        self,
        grid: Optional[GridMap] = None,
        prioritize_streets: bool = True,
        allow_right_angle_turns: bool = True,
    ) -> None:
        """Create a planner.

        Args:
            grid: Grid map used for street lookups (a new one if omitted).
            prioritize_streets: Prefer corners whose segments lie on streets.
            allow_right_angle_turns: Permit a single right-angle turn between
                two aligned segments. When False, only straight routes are
                produced for aligned points and an L-route is still used for
                unaligned points because a straight diagonal is not a
                street route.
        """
        self.grid = grid if grid is not None else GridMap()
        self.prioritize_streets = prioritize_streets
        self.allow_right_angle_turns = allow_right_angle_turns

    def _segment_on_street(self, a: Point, b: Point) -> bool:
        """Return True when the axis-aligned segment a->b runs along a street."""
        if a[1] == b[1]:
            return is_street_row(cell_index(a[1]))
        if a[0] == b[0]:
            return is_street_col(cell_index(a[0]))
        return False

    def _street_score(self, start: Point, corner: Point, goal: Point) -> int:
        """Count how many segments of a candidate corner lie on streets."""
        return int(self._segment_on_street(start, corner)) + int(
            self._segment_on_street(corner, goal)
        )

    def plan(self, start: Point, goal: Point, speed: int = 1) -> Route:
        """Plan a route from ``start`` to ``goal``.

        Args:
            start: Current position ``(x, y)``.
            goal: Target position ``(x, y)``.
            speed: Units per tick, used to estimate travel time.

        Returns:
            A Route. Waypoints exclude the start point and end at the goal.

        Raises:
            ValueError: If speed is not positive.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return Route([], 0.0, 0, False)

        distance = float(manhattan(start, goal))
        estimated = int(math.ceil(distance / speed))

        if start[0] == goal[0] or start[1] == goal[1]:
            # Special case: directly above/below (or beside) the target.
            return Route([goal], distance, estimated, True)

        corner_h = (goal[0], start[1])  # horizontal first, then vertical
        corner_v = (start[0], goal[1])  # vertical first, then horizontal
        corner = corner_h
        if self.prioritize_streets:
            if self._street_score(start, corner_v, goal) > self._street_score(
                start, corner_h, goal
            ):
                corner = corner_v
        return Route([corner, goal], distance, estimated, False)
