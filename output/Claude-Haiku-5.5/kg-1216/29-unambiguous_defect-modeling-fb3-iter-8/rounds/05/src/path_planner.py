"""Grid-based path planning for the food delivery simulator.

The city is an 800x800 unit square divided into an 8x8 grid of 100x100
cells. Streets run along grid lines (an x or y coordinate that is a
multiple of 100). Points whose coordinates are both multiples of 100 are
restaurant/customer locations (intersections). All other points are roads,
including grid cell centres such as (50, 50).

Routes are computed with Dijkstra's algorithm over the intersections.
Every move is a straight street segment, and each right-angle turn adds a
small penalty so that the planner prefers straight streets.
"""

import heapq
import logging
import math
import random
from typing import List, Optional, Sequence, Tuple

logger = logging.getLogger(__name__)

MAP_SIZE = 800
CELL_SIZE = 100
GRID_CELLS = MAP_SIZE // CELL_SIZE
TURN_PENALTY = 10
DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
_NO_DIRECTION = -1

Point = Tuple[int, int]

_ROAD_POINTS_CACHE: Optional[List[Point]] = None


def _snap_axis(value: int) -> int:
    """Snap one coordinate to the nearest multiple of CELL_SIZE in range.

    Args:
        value: Raw coordinate value.

    Returns:
        The nearest grid line coordinate, clamped to 0..MAP_SIZE.
    """
    value = int(value)
    snapped = ((value + CELL_SIZE // 2) // CELL_SIZE) * CELL_SIZE
    return max(0, min(MAP_SIZE, snapped))


def snap_to_grid(x: int, y: int) -> Point:
    """Convert raw input coordinates to the nearest grid intersection.

    Args:
        x: Raw x coordinate.
        y: Raw y coordinate.

    Returns:
        A tuple ``(x, y)`` where both values are multiples of CELL_SIZE.
    """
    return _snap_axis(x), _snap_axis(y)


class PathPlanner:
    """Computes street-following routes on the 8x8 grid.

    Attributes:
        turn_penalty: Extra cost added for each right-angle turn.
    """

    def __init__(self, turn_penalty: int = TURN_PENALTY) -> None:
        """Create a planner.

        Args:
            turn_penalty: Non-negative extra cost per turn.

        Raises:
            ValueError: If the turn penalty is negative.
        """
        if turn_penalty < 0:
            raise ValueError("turn penalty must not be negative")
        self.turn_penalty = int(turn_penalty)

    @staticmethod
    def all_intersections() -> List[Point]:
        """Return every intersection (node) of the street grid.

        Returns:
            List of 81 ``(x, y)`` tuples with coordinates 0, 100, ..., 800.
        """
        steps = range(0, MAP_SIZE + 1, CELL_SIZE)
        return [(x, y) for x in steps for y in steps]

    @staticmethod
    def all_road_points() -> List[Point]:
        """Return every road point on a street that is not an intersection.

        Returns:
            List of ``(x, y)`` tuples where exactly one coordinate is a
            multiple of 100. Computed once and cached.
        """
        global _ROAD_POINTS_CACHE
        if _ROAD_POINTS_CACHE is None:
            points: List[Point] = []
            nodes = range(0, MAP_SIZE + 1, CELL_SIZE)
            for gx in nodes:
                for y in range(MAP_SIZE + 1):
                    if y % CELL_SIZE != 0:
                        points.append((gx, y))
            for gy in nodes:
                for x in range(MAP_SIZE + 1):
                    if x % CELL_SIZE != 0:
                        points.append((x, gy))
            _ROAD_POINTS_CACHE = points
        return list(_ROAD_POINTS_CACHE)

    @staticmethod
    def random_road_point(rng: Optional[random.Random] = None) -> Point:
        """Pick a random street position that is not an intersection.

        Args:
            rng: Optional random generator; the module RNG is used when
                omitted.

        Returns:
            A road point ``(x, y)`` strictly between two intersections.
        """
        chooser = rng if rng is not None else random
        return chooser.choice(PathPlanner.all_road_points())

    @staticmethod
    def road_endpoints(point: Sequence[int]) -> List[Point]:
        """Return the intersections that bound the street containing a point.

        Args:
            point: A point lying on a street (one coordinate a multiple of
                100).

        Returns:
            ``[point]`` when the point is already an intersection, otherwise
            the two intersections at either end of its street segment.
        """
        x, y = int(point[0]), int(point[1])
        if x % CELL_SIZE == 0 and y % CELL_SIZE == 0:
            return [(x, y)]
        if x % CELL_SIZE == 0:
            low = (y // CELL_SIZE) * CELL_SIZE
            return [(x, low), (x, low + CELL_SIZE)]
        low = (x // CELL_SIZE) * CELL_SIZE
        return [(low, y), (low + CELL_SIZE, y)]

    @staticmethod
    def street_exits(point: Sequence[int]) -> List[Point]:
        """Return the street points reachable by one axis-aligned move.

        Used for points inside a block (neither coordinate a multiple of
        100): the four surrounding street points are the exits.

        Args:
            point: A road point inside a block.

        Returns:
            Up to four street points ``(x, y)`` on the block edges.
        """
        x, y = int(point[0]), int(point[1])
        x_low = (x // CELL_SIZE) * CELL_SIZE
        y_low = (y // CELL_SIZE) * CELL_SIZE
        candidates = [
            (x_low, y),
            (x_low + CELL_SIZE, y),
            (x, y_low),
            (x, y_low + CELL_SIZE),
        ]
        return [p for p in candidates
                if PathPlanner.is_road(p) and p != (x, y)]

    @staticmethod
    def is_intersection(point: Sequence[int]) -> bool:
        """Check whether a point is a grid intersection.

        Args:
            point: ``(x, y)`` pair.

        Returns:
            True when both coordinates are multiples of CELL_SIZE in range.
        """
        x, y = int(point[0]), int(point[1])
        return (
            0 <= x <= MAP_SIZE
            and 0 <= y <= MAP_SIZE
            and x % CELL_SIZE == 0
            and y % CELL_SIZE == 0
        )

    @staticmethod
    def is_road(point: Sequence[int]) -> bool:
        """Check whether a point is a road point.

        Per the PRD, points at integer hundreds (both coordinates multiples
        of 100) are restaurant/customer locations; every other point inside
        the map is a road.

        Args:
            point: ``(x, y)`` pair.

        Returns:
            True if the point is inside the map and not an intersection.
        """
        x, y = int(point[0]), int(point[1])
        return (
            0 <= x <= MAP_SIZE
            and 0 <= y <= MAP_SIZE
            and not PathPlanner.is_intersection((x, y))
        )

    def plan(self, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Compute the preferred street route between two intersections.

        Args:
            start: Starting intersection ``(x, y)``.
            goal: Destination intersection ``(x, y)``.

        Returns:
            List of intersections beginning with ``start`` and ending with
            ``goal``. A route to the same point is ``[start]``.

        Raises:
            ValueError: If either endpoint is not an intersection.
            RuntimeError: If no route exists (should not happen on this map).
        """
        start_point = (int(start[0]), int(start[1]))
        goal_point = (int(goal[0]), int(goal[1]))
        for point in (start_point, goal_point):
            if not self.is_intersection(point):
                raise ValueError(f"{point} is not a grid intersection")

        if start_point == goal_point:
            return [start_point]

        best = {(start_point[0], start_point[1], _NO_DIRECTION): 0}
        parent = {}
        heap = [(0, start_point[0], start_point[1], _NO_DIRECTION)]

        while heap:
            cost, x, y, direction = heapq.heappop(heap)
            state = (x, y, direction)
            if cost > best.get(state, math.inf):
                continue
            if (x, y) == goal_point:
                return self._rebuild(parent, state)

            for next_dir, (dx, dy) in enumerate(DIRECTIONS):
                nx = x + dx * CELL_SIZE
                ny = y + dy * CELL_SIZE
                if not (0 <= nx <= MAP_SIZE and 0 <= ny <= MAP_SIZE):
                    continue
                step = CELL_SIZE
                if direction != _NO_DIRECTION and next_dir != direction:
                    step += self.turn_penalty
                new_cost = cost + step
                new_state = (nx, ny, next_dir)
                if new_cost < best.get(new_state, math.inf):
                    best[new_state] = new_cost
                    parent[new_state] = state
                    heapq.heappush(heap, (new_cost, nx, ny, next_dir))

        raise RuntimeError(f"no path from {start_point} to {goal_point}")

    @staticmethod
    def _rebuild(parent: dict, end_state: tuple) -> List[Point]:
        """Rebuild the list of intersections from the parent map.

        Args:
            parent: Mapping from search state to predecessor state.
            end_state: Final search state reached.

        Returns:
            Ordered list of intersections from start to end.
        """
        path: List[Point] = []
        state = end_state
        while True:
            path.append((state[0], state[1]))
            if state not in parent:
                break
            state = parent[state]
        path.reverse()
        return path

    @staticmethod
    def path_length(path: Sequence[Sequence[int]]) -> int:
        """Compute the total street length of a route.

        Args:
            path: Ordered list of points.

        Returns:
            Sum of Manhattan distances between consecutive points.
        """
        total = 0
        for (ax, ay), (bx, by) in zip(path, path[1:]):
            total += abs(bx - ax) + abs(by - ay)
        return total

    @staticmethod
    def is_straight(path: Sequence[Sequence[int]]) -> bool:
        """Check whether a route runs in a single straight line.

        This covers the special case where the target is directly above or
        below (or beside) the rider.

        Args:
            path: Ordered list of points.

        Returns:
            True if the route has at least one segment and all points share
            the same x or the same y coordinate.
        """
        if len(path) < 2:
            return False
        xs = {point[0] for point in path}
        ys = {point[1] for point in path}
        return len(xs) == 1 or len(ys) == 1
