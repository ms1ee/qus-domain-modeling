"""Grid-based path planning for the 8x8 dispatch map.

The city is an 8x8 grid of 100x100 unit cells. Cells whose column or row
index is even are streets; cells where both indices are odd are blocks.
Movement is restricted to the four neighbouring cells (right-angle turns
and straight lines only). Street cells are cheaper to enter, so routes
prefer streets over blocks.

Rider positions are always cell centres (``index * 100 + 50``) when at rest.
"""

import heapq
from typing import List, Tuple

from config import CELL_SIZE, GRID_SIZE, SETTINGS

Point = Tuple[int, int]
Cell = Tuple[int, int]

HALF_CELL = CELL_SIZE // 2
NEIGHBOUR_OFFSETS = ((1, 0), (-1, 0), (0, 1), (0, -1))


def clamp_index(value: int) -> int:
    """Convert a coordinate in units to a grid index clamped to the map.

    Args:
        value: Coordinate in units (0-800).

    Returns:
        Grid index in the range 0..GRID_SIZE-1.
    """
    return max(0, min(GRID_SIZE - 1, value // CELL_SIZE))


def to_cell_index(x: int, y: int) -> Cell:
    """Return the grid cell ``(column, row)`` containing point ``(x, y)``."""
    return clamp_index(x), clamp_index(y)


def cell_center(gx: int, gy: int) -> Point:
    """Return the centre point (in units) of grid cell ``(gx, gy)``.

    Implements ``center = (grid // 100) * 100 + 50`` per axis.
    """
    return gx * CELL_SIZE + HALF_CELL, gy * CELL_SIZE + HALF_CELL


def to_cell_center(x: int, y: int) -> Point:
    """Snap raw coordinates to the centre of the cell that contains them."""
    return cell_center(*to_cell_index(x, y))


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def is_street_cell(gx: int, gy: int) -> bool:
    """Return True when the cell lies on a street (even column or row)."""
    return gx % 2 == 0 or gy % 2 == 0


class PathPlanner:
    """Computes street-preferring routes across the grid."""

    @staticmethod
    def cost_of(cell: Cell) -> int:
        """Return the traversal cost of entering ``cell``."""
        if is_street_cell(*cell):
            return SETTINGS["street_cost"]
        return SETTINGS["block_cost"]

    @classmethod
    def plan(cls, start: Point, goal: Point) -> Tuple[List[Point], bool]:
        """Plan a route from ``start`` to ``goal`` using Dijkstra's algorithm.

        Riders may share cells, so no reservation is needed and the planner
        cannot produce deadlocks between riders. A rider that is directly
        above or below its target (same grid column) is flagged as a
        special case so callers can apply the straight-line strategy.

        Args:
            start: Current position in units.
            goal: Target position in units.

        Returns:
            A tuple ``(waypoints, special_case)``. ``waypoints`` is the list
            of cell centres to visit in order, excluding the start.
        """
        start_cell = to_cell_index(*start)
        goal_cell = to_cell_index(*goal)
        special = start_cell[0] == goal_cell[0] and start_cell != goal_cell
        if start_cell == goal_cell:
            return [], False

        dist = {start_cell: 0}
        prev = {}
        heap = [(0, start_cell)]
        while heap:
            cost, node = heapq.heappop(heap)
            if node == goal_cell:
                break
            if cost > dist[node]:
                continue
            for dx, dy in NEIGHBOUR_OFFSETS:
                nxt = (node[0] + dx, node[1] + dy)
                if not (0 <= nxt[0] < GRID_SIZE and 0 <= nxt[1] < GRID_SIZE):
                    continue
                new_cost = cost + cls.cost_of(nxt)
                if new_cost < dist.get(nxt, float("inf")):
                    dist[nxt] = new_cost
                    prev[nxt] = node
                    heapq.heappush(heap, (new_cost, nxt))

        if goal_cell not in dist:
            return [], special

        waypoints: List[Point] = []
        node = goal_cell
        while node != start_cell:
            waypoints.append(cell_center(*node))
            node = prev[node]
        waypoints.reverse()
        return waypoints, special
