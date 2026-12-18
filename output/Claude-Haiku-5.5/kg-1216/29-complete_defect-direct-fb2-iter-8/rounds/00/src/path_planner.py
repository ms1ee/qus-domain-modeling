"""Grid-based path planning for riders.

The planner runs Dijkstra's algorithm over the 8x8 cell lattice. Each turn
carries a small penalty, so routes prefer straight street segments and
right-angle turns are used only when they shorten the trip.
"""

from __future__ import annotations

import heapq
import math

from grid import GRID_DIM, cell_to_center, in_grid, point_to_cell

DIRECTIONS = ((1, 0), (-1, 0), (0, 1), (0, -1))
DEFAULT_TURN_PENALTY = 2


def alignment(origin: tuple[int, int], target: tuple[int, int]) -> str | None:
    """Describe whether the target lies directly above, below, left or right.

    Used to detect the special case where a rider shares a street line with
    its destination and can move in a single straight segment.

    Args:
        origin: Current point.
        target: Destination point.

    Returns:
        One of ``"target_above"``, ``"target_below"``, ``"target_right"``,
        ``"target_left"``, or ``None`` when the points are not aligned.
    """
    if origin[0] == target[0] and origin[1] != target[1]:
        return "target_above" if target[1] > origin[1] else "target_below"
    if origin[1] == target[1] and origin[0] != target[0]:
        return "target_right" if target[0] > origin[0] else "target_left"
    return None


def route_length(points: list[tuple[int, int]]) -> int:
    """Return the total Manhattan length of a polyline.

    Args:
        points: Ordered list of route points.

    Returns:
        Sum of segment lengths in map units.
    """
    total = 0
    for a, b in zip(points, points[1:]):
        total += abs(a[0] - b[0]) + abs(a[1] - b[1])
    return total


def estimate_ticks(distance: int, speed: int) -> int:
    """Estimate how many ticks are needed to travel a distance.

    Args:
        distance: Distance in map units.
        speed: Rider speed in units per tick.

    Returns:
        Number of ticks, rounded up.

    Raises:
        ValueError: If the speed is not positive.
    """
    if speed <= 0:
        raise ValueError("speed must be positive")
    return -(-distance // speed)


class PathPlanner:
    """Plans street-following routes across the 8x8 grid.

    Attributes:
        turn_penalty: Extra cost added for each change of direction.
    """

    def __init__(self, turn_penalty: int = DEFAULT_TURN_PENALTY) -> None:
        """Create a planner.

        Args:
            turn_penalty: Extra cost applied for each right-angle turn.
        """
        self.turn_penalty = turn_penalty

    def plan_cells(
        self, start: tuple[int, int], goal: tuple[int, int]
    ) -> list[tuple[int, int]]:
        """Return the cheapest cell sequence from ``start`` to ``goal``.

        Args:
            start: Start cell ``(i, j)``.
            goal: Goal cell ``(i, j)``.

        Returns:
            List of cells including both endpoints.

        Raises:
            ValueError: If either cell lies outside the grid.
        """
        if not in_grid(*start) or not in_grid(*goal):
            raise ValueError(f"cell outside {GRID_DIM}x{GRID_DIM} grid")
        if start == goal:
            return [start]

        start_state = (start, -1)
        best: dict[tuple, float] = {start_state: 0}
        prev: dict[tuple, tuple] = {}
        heap: list[tuple[float, tuple[int, int], int]] = [(0, start, -1)]

        while heap:
            cost, cell, direction = heapq.heappop(heap)
            state = (cell, direction)
            if cost > best.get(state, math.inf):
                continue
            if cell == goal:
                return self._rebuild(state, prev)
            for new_dir, (dx, dy) in enumerate(DIRECTIONS):
                nxt = (cell[0] + dx, cell[1] + dy)
                if not in_grid(*nxt):
                    continue
                step = 1
                if direction != -1 and direction != new_dir:
                    step += self.turn_penalty
                new_state = (nxt, new_dir)
                new_cost = cost + step
                if new_cost < best.get(new_state, math.inf):
                    best[new_state] = new_cost
                    prev[new_state] = state
                    heapq.heappush(heap, (new_cost, nxt, new_dir))
        raise ValueError("no route found between the given cells")

    @staticmethod
    def _rebuild(
        state: tuple, prev: dict[tuple, tuple]
    ) -> list[tuple[int, int]]:
        """Walk the predecessor map back to the start and return the cells."""
        cells: list[tuple[int, int]] = []
        while True:
            cells.append(state[0])
            if state in prev:
                state = prev[state]
            else:
                break
        cells.reverse()
        return cells

    def plan_route(
        self, start: tuple[int, int], goal: tuple[int, int]
    ) -> list[tuple[int, int]]:
        """Return the street route between two cell-centre points.

        Args:
            start: Starting point (normally a cell centre).
            goal: Destination point (normally a cell centre).

        Returns:
            Ordered list of points beginning with ``start`` and ending at the
            centre of the goal cell.
        """
        cells = self.plan_cells(point_to_cell(*start), point_to_cell(*goal))
        points = [tuple(start)]
        for cell in cells[1:]:
            points.append(cell_to_center(*cell))
        return points
