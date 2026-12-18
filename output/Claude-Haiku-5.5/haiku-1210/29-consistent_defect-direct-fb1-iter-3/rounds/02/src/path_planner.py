"""Grid-based path planning for the 800x800 street network.

The city is an 8x8 grid of 100x100 cells. Every line whose x or y coordinate
is a multiple of 100 is a street, and intersections (both coordinates at
multiples of 100) are the only places where a rider can turn or stop. The
planner uses Dijkstra's algorithm over (intersection, heading) states, so it
returns shortest routes that prefer straight movement and right-angle turns.
"""

import heapq
from typing import List, Tuple

MAP_SIZE = 800
CELL_SIZE = 100
TURN_PENALTY = 0.5
_DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))

Point = Tuple[int, int]


def path_length(points: List[Point]) -> int:
    """Return the total Manhattan length of a polyline of waypoints.

    Args:
        points: Consecutive waypoints along streets.

    Returns:
        Total length in map units.
    """
    total = 0
    for first, second in zip(points, points[1:]):
        total += abs(second[0] - first[0]) + abs(second[1] - first[1])
    return total


class PathPlanner:
    """Compute street-following routes between road intersections."""

    @staticmethod
    def is_intersection(x: int, y: int) -> bool:
        """Return True if ``(x, y)`` is a valid intersection on the map.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when both coordinates are multiples of 100 within the map.
        """
        return (
            0 <= x <= MAP_SIZE
            and 0 <= y <= MAP_SIZE
            and x % CELL_SIZE == 0
            and y % CELL_SIZE == 0
        )

    @staticmethod
    def is_on_street(x: int, y: int) -> bool:
        """Return True if ``(x, y)`` lies on a street grid line.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when x or y is a multiple of 100.
        """
        return x % CELL_SIZE == 0 or y % CELL_SIZE == 0

    @staticmethod
    def grid_center(x: int, y: int) -> Point:
        """Return the center point of the grid cell containing ``(x, y)``.

        Uses ``center = (coord // 100) * 100 + 50`` and clamps inputs at the
        map edge so the center stays inside the 800x800 area.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            The ``(center_x, center_y)`` pair.
        """
        cx = (min(x, MAP_SIZE - 1) // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2
        cy = (min(y, MAP_SIZE - 1) // CELL_SIZE) * CELL_SIZE + CELL_SIZE // 2
        return cx, cy

    def find_path(self, start: Point, goal: Point) -> List[Point]:
        """Find the shortest street route from ``start`` to ``goal``.

        The start point is excluded from the result; the goal is the final
        element. Both points must be intersections.

        Args:
            start: Starting intersection.
            goal: Destination intersection.

        Returns:
            Ordered list of waypoints ending at ``goal``. Empty when the two
            points are identical.

        Raises:
            ValueError: If either point is not an intersection on the map.
            RuntimeError: If no route exists (should not happen on this grid).
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        for point in (start, goal):
            if not self.is_intersection(*point):
                raise ValueError(
                    f"Point {point} is not a road intersection on the grid"
                )
        if start == goal:
            return []

        start_state = (start[0], start[1], -1)
        best = {start_state: 0.0}
        parent = {}
        heap = [(0.0, start_state)]

        while heap:
            cost, state = heapq.heappop(heap)
            if cost > best.get(state, float("inf")):
                continue
            x, y, last_dir = state
            if (x, y) == goal:
                return self._reconstruct(parent, state)
            for dir_index, (dx, dy) in enumerate(_DIRECTIONS):
                nx = x + dx * CELL_SIZE
                ny = y + dy * CELL_SIZE
                if not (0 <= nx <= MAP_SIZE and 0 <= ny <= MAP_SIZE):
                    continue
                step = 1.0
                if last_dir != -1 and dir_index != last_dir:
                    step += TURN_PENALTY
                next_state = (nx, ny, dir_index)
                next_cost = cost + step
                if next_cost < best.get(next_state, float("inf")):
                    best[next_state] = next_cost
                    parent[next_state] = state
                    heapq.heappush(heap, (next_cost, next_state))
        raise RuntimeError(f"No route found from {start} to {goal}")

    @staticmethod
    def _reconstruct(parent: dict, state: tuple) -> List[Point]:
        """Rebuild the waypoint list from the parent map.

        Args:
            parent: Mapping from search state to predecessor state.
            state: Final state reached at the goal.

        Returns:
            Waypoints in travel order, excluding the start point.
        """
        points = []
        current = state
        while current in parent:
            points.append((current[0], current[1]))
            current = parent[current]
        points.reverse()
        return points
