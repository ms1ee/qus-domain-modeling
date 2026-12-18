"""Grid-based route planning.

Routes are computed on a lattice of points spaced 50 units apart. Movement
between two adjacent lattice points is allowed along streets (the fixed
coordinate is a multiple of 100) at street cost. Non-street steps are only
allowed as connectors that enter or leave the start or goal cell center,
which is how riders reach restaurants and customers. Street steps are
cheaper, so the planner prefers following streets.

Riders never block each other inside the planner. Conflicts are resolved at
run time by the system (see SystemManager.tick): a rider waits only for
lower-ID riders, so no circular wait (deadlock) can occur.
"""

import heapq
import math
from dataclasses import dataclass, field

from grid import (CELL_SIZE, GRID_DIM, LATTICE_STEP, Grid, Location)

STREET_COST = 1
CONNECTOR_COST = 2


@dataclass
class Route:
    """A planned route.

    Attributes:
        waypoints: Lattice points visited after the start (Location objects).
        total_distance: Total travelled distance in map units.
        estimated_ticks: Ticks needed at the planned speed.
    """

    waypoints: list = field(default_factory=list)
    total_distance: int = 0
    estimated_ticks: int = 0


class PathPlanner:
    """Computes street-first routes on the 8x8 grid.

    Attributes:
        grid_size: Number of cells per side.
        cell_size: Edge length of a cell.
        map_size: Edge length of the whole map.
        step: Lattice spacing in map units.
        grid: Grid model used by the planner.
    """

    def __init__(self, grid_size=GRID_DIM, cell_size=CELL_SIZE):
        self.grid_size = grid_size
        self.cell_size = cell_size
        self.map_size = grid_size * cell_size
        self.step = LATTICE_STEP
        self.grid = Grid(grid_size, grid_size, cell_size)

    def is_special_case(self, start, goal):
        """Return True when the goal is directly above or below the start.

        "Directly above or below" means both points share the same x
        coordinate, so the rider moves in a straight vertical line.
        """
        return start[0] == goal[0]

    def _neighbors(self, node, special):
        """Yield ``(neighbor, cost)`` pairs reachable from ``node``."""
        x, y = node
        for dx, dy in ((1, 0), (-1, 0), (0, 1), (0, -1)):
            nx = x + dx * self.step
            ny = y + dy * self.step
            if not (0 <= nx <= self.map_size and 0 <= ny <= self.map_size):
                continue
            if dy == 0:
                on_street = y % self.cell_size == 0
            else:
                on_street = x % self.cell_size == 0
            if on_street:
                yield (nx, ny), STREET_COST
            elif (nx, ny) in special or node in special:
                yield (nx, ny), CONNECTOR_COST

    def find_path(self, start, goal):
        """Compute the lowest-cost lattice path from ``start`` to ``goal``.

        Args:
            start: Tuple (x, y) of the starting lattice point.
            goal: Tuple (x, y) of the destination lattice point.

        Returns:
            List of (x, y) tuples from start to goal, inclusive.

        Raises:
            RuntimeError: If no path exists.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        special = {start, goal}
        dist = {start: 0}
        prev = {}
        heap = [(0, start)]
        while heap:
            cost, node = heapq.heappop(heap)
            if node == goal:
                break
            if cost > dist.get(node, math.inf):
                continue
            for nb, step_cost in self._neighbors(node, special):
                new_cost = cost + step_cost
                if new_cost < dist.get(nb, math.inf):
                    dist[nb] = new_cost
                    prev[nb] = node
                    heapq.heappush(heap, (new_cost, nb))
        if goal not in dist:
            raise RuntimeError(f"no route from {start} to {goal}")
        path = [goal]
        while path[-1] != start:
            path.append(prev[path[-1]])
        path.reverse()
        return path

    def plan(self, start, goal, speed=50):
        """Plan a single leg from ``start`` to ``goal``.

        Args:
            start: Tuple (x, y) of the current position.
            goal: Tuple (x, y) of the destination.
            speed: Rider speed in units per tick.

        Returns:
            A Route describing the leg.
        """
        return self.plan_sequence(start, [goal], speed)

    def plan_sequence(self, start, goals, speed=50):
        """Plan a continuous route visiting ``goals`` in order.

        Used for the multi-destination path (restaurant then customer).

        Args:
            start: Tuple (x, y) of the current position.
            goals: Ordered list of (x, y) destinations.
            speed: Rider speed in units per tick.

        Returns:
            A Route covering all legs.
        """
        current = (int(start[0]), int(start[1]))
        waypoints = []
        total = 0
        for goal in goals:
            path = self.find_path(current, goal)
            for x, y in path[1:]:
                waypoints.append(Location.from_point(x, y))
            total += (len(path) - 1) * self.step
            current = (int(goal[0]), int(goal[1]))
        ticks = math.ceil(total / speed) if speed > 0 else 0
        return Route(waypoints=waypoints, total_distance=total, estimated_ticks=ticks)
