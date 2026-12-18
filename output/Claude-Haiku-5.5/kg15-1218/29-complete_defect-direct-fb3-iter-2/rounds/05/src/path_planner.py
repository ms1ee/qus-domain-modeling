"""Grid-based path planning for riders on the 8x8 street map.

Riders travel between cell centres. Consecutive waypoints are always
adjacent along a street (one axis changes at a time), so every movement
follows a street segment. Routes prefer straight lines by penalising turns,
and aligned targets (directly above or below / beside the rider) are reached
by a straight line. A start point that is not on a cell centre (for example
a rider spawned at a street intersection) is first moved along the streets
to the centre of its cell.
"""

import heapq
import math
from typing import List, Sequence, Tuple

from order_model import CELL_SIZE, GRID_SIZE, cell_index, manhattan, to_cell_center

Point = Tuple[int, int]
Cell = Tuple[int, int]

TURN_PENALTY = 0.5
_DIRECTIONS: Tuple[Cell, ...] = ((1, 0), (0, 1), (-1, 0), (0, -1))
_NO_DIRECTION = -1


def _sign(value: int) -> int:
    """Return -1, 0 or 1 according to the sign of ``value``."""
    return (value > 0) - (value < 0)


class PathPlanner:
    """Pathfinding logic for the grid street network.

    All methods are class or static methods; the planner holds no state.
    """

    @staticmethod
    def to_cell(point: Point) -> Cell:
        """Return the grid cell ``(gx, gy)`` that contains a map point.

        Args:
            point: Map point ``(x, y)``.

        Returns:
            Grid cell indices.
        """
        return cell_index(int(point[0])), cell_index(int(point[1]))

    @staticmethod
    def to_point(cell: Cell) -> Point:
        """Return the centre point of a grid cell.

        Args:
            cell: Grid cell indices ``(gx, gy)``.

        Returns:
            Cell centre ``(x, y)``.
        """
        return to_cell_center(cell[0] * CELL_SIZE, cell[1] * CELL_SIZE)

    @staticmethod
    def _snap_to_center(start: Point) -> Tuple[List[Point], Point]:
        """Compute the street moves that bring ``start`` to its cell centre.

        The x coordinate is aligned first, then the y coordinate, so every
        step follows a street.

        Args:
            start: Starting position, possibly off the cell-centre lattice.

        Returns:
            Tuple ``(waypoints, centre)`` where ``waypoints`` excludes the
            start and ends at ``centre`` (empty if already at the centre).
        """
        center = to_cell_center(start[0], start[1])
        points: List[Point] = []
        cur = (int(start[0]), int(start[1]))
        if cur[0] != center[0]:
            cur = (center[0], cur[1])
            points.append(cur)
        if cur[1] != center[1]:
            cur = (cur[0], center[1])
            points.append(cur)
        return points, center

    @classmethod
    def plan(cls, start: Sequence[int], goal: Sequence[int]) -> List[Point]:
        """Plan a street route from ``start`` to ``goal``.

        Args:
            start: Current rider position ``(x, y)``; may be off-centre.
            goal: Destination ``(x, y)``, normally a cell centre.

        Returns:
            Ordered waypoints excluding ``start`` and including ``goal``.
            An empty list means no movement is needed.
        """
        snap, center = cls._snap_to_center((start[0], start[1]))
        start_cell = cls.to_cell(center)
        goal_cell = cls.to_cell((goal[0], goal[1]))
        if start_cell == goal_cell:
            return snap
        if start_cell[0] == goal_cell[0] or start_cell[1] == goal_cell[1]:
            # Special case: target directly above/below or beside the rider.
            return snap + cls._straight_line(start_cell, goal_cell)
        return snap + cls._dijkstra(start_cell, goal_cell)

    @classmethod
    def _straight_line(cls, start: Cell, goal: Cell) -> List[Point]:
        """Return waypoints of a straight street route between aligned cells.

        Args:
            start: Starting grid cell.
            goal: Goal grid cell sharing a row or column with ``start``.

        Returns:
            Waypoints excluding the start cell.
        """
        points: List[Point] = []
        x, y = start
        while (x, y) != goal:
            x += _sign(goal[0] - x)
            y += _sign(goal[1] - y)
            points.append(cls.to_point((x, y)))
        return points

    @classmethod
    def _dijkstra(cls, start: Cell, goal: Cell) -> List[Point]:
        """Find the cheapest street route, penalising right-angle turns.

        The search runs over ``(cell, last_direction)`` states so that a turn
        can be charged :data:`TURN_PENALTY`.

        Args:
            start: Starting grid cell.
            goal: Goal grid cell.

        Returns:
            Waypoints excluding the start cell, or an empty list if no path
            exists (should not happen on a fully connected grid).
        """
        start_state = (start[0], start[1], _NO_DIRECTION)
        best = {start_state: 0.0}
        parent = {}
        heap = [(0.0, 0, start_state)]
        counter = 1
        goal_state = None

        while heap:
            cost, _, state = heapq.heappop(heap)
            if cost > best.get(state, math.inf):
                continue
            x, y, direction = state
            if (x, y) == goal:
                goal_state = state
                break
            for new_dir, (dx, dy) in enumerate(_DIRECTIONS):
                nx, ny = x + dx, y + dy
                if not (0 <= nx < GRID_SIZE and 0 <= ny < GRID_SIZE):
                    continue
                step = 1.0
                if direction != _NO_DIRECTION and direction != new_dir:
                    step += TURN_PENALTY
                next_state = (nx, ny, new_dir)
                new_cost = cost + step
                if new_cost < best.get(next_state, math.inf):
                    best[next_state] = new_cost
                    parent[next_state] = state
                    heapq.heappush(heap, (new_cost, counter, next_state))
                    counter += 1

        if goal_state is None:
            return []

        cells: List[Cell] = []
        state = goal_state
        while state != start_state:
            cells.append((state[0], state[1]))
            state = parent[state]
        cells.reverse()
        return [cls.to_point(cell) for cell in cells]

    @classmethod
    def plan_multi_stop(cls, start: Sequence[int],
                        stops: Sequence[Sequence[int]]) -> List[Point]:
        """Plan a continuous route visiting several stops.

        Stops are visited greedily, always moving to the nearest remaining
        stop, which keeps the total travel short for multi-destination trips.

        Args:
            start: Starting position ``(x, y)``.
            stops: Destinations to visit.

        Returns:
            Concatenated waypoints for the whole tour.
        """
        remaining = [(s[0], s[1]) for s in stops]
        current = (start[0], start[1])
        route: List[Point] = []
        while remaining:
            nxt = min(remaining, key=lambda s: manhattan(current, s))
            route.extend(cls.plan(current, nxt))
            current = nxt
            remaining.remove(nxt)
        return route

    @staticmethod
    def route_length(start: Sequence[int], points: Sequence[Sequence[int]]) -> int:
        """Return the total Manhattan length of a waypoint sequence.

        Args:
            start: Starting position.
            points: Waypoints in travel order.

        Returns:
            Sum of segment lengths in map units.
        """
        total = 0
        current = (start[0], start[1])
        for point in points:
            total += manhattan(current, point)
            current = (point[0], point[1])
        return total

    @staticmethod
    def estimate_ticks(length: int, speed: int) -> int:
        """Estimate how many ticks a route of ``length`` takes at ``speed``.

        Args:
            length: Route length in map units.
            speed: Rider speed in units per tick.

        Returns:
            Ceiling of ``length / speed``.
        """
        if speed <= 0:
            raise ValueError("speed must be positive")
        return math.ceil(length / speed)
