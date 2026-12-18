"""Grid-based path planning that prioritises travel along streets."""

from collections import deque

from config import CELL_SIZE, GRID_SIZE, HALF_CELL, LATTICE_STEP
from grid_map import GridMap, manhattan


class PathPlanner:
    """Plans right-angle, street-following routes on the 8x8 grid.

    Routes are sequences of waypoints on a 50-unit lattice. Each waypoint is
    adjacent (horizontally or vertically) to the previous one. Destinations
    that are cell centres are reached through the bottom-left street
    intersection of their cell, followed by a short final approach.
    """

    def __init__(self, grid_size=GRID_SIZE, cell_size=CELL_SIZE):
        """Create a planner bound to a square grid.

        Args:
            grid_size: Number of cells per side.
            cell_size: Edge length of one cell in units.

        Raises:
            ValueError: If sizes are not positive.
        """
        if grid_size <= 0 or cell_size <= 0:
            raise ValueError("Grid size and cell size must be positive.")
        self.grid_size = grid_size
        self.cell_size = cell_size
        side = grid_size * cell_size
        self.grid = GridMap(side, side, cell_size)
        self.step = LATTICE_STEP

    def snap_to_road(self, x, y):
        """Move an off-street point onto the nearest street with an axis-aligned step.

        Args:
            x: x coordinate.
            y: y coordinate.

        Returns:
            tuple[int, int]: A road point reachable by a vertical move.
        """
        if self.grid.is_road(x, y):
            return (x, y)
        return (x, y - y % self.cell_size)

    def _neighbors(self, node):
        """Yield street neighbours of a lattice node.

        Args:
            node: Lattice point ``(x, y)``.

        Yields:
            tuple[int, int]: Adjacent road points one lattice step away.
        """
        x, y = node
        for dx, dy in ((self.step, 0), (-self.step, 0), (0, self.step), (0, -self.step)):
            nx, ny = x + dx, y + dy
            if self.grid.is_road(nx, ny):
                yield (nx, ny)

    def shortest_street_path(self, start, goal):
        """Find the shortest street path between two road points using BFS.

        Args:
            start: Starting road point (lattice aligned).
            goal: Destination road point (lattice aligned).

        Returns:
            list[tuple[int, int]]: Waypoints after ``start`` up to and
            including ``goal``. Empty when the points coincide.

        Raises:
            ValueError: If a point is not on a street or the goal is unreachable.
        """
        start = tuple(start)
        goal = tuple(goal)
        if not self.grid.is_road(*start) or not self.grid.is_road(*goal):
            raise ValueError(f"Path endpoints must lie on streets: {start} -> {goal}")
        if start == goal:
            return []
        parents = {start: None}
        queue = deque([start])
        found = False
        while queue:
            node = queue.popleft()
            if node == goal:
                found = True
                break
            for neighbour in self._neighbors(node):
                if neighbour not in parents:
                    parents[neighbour] = node
                    queue.append(neighbour)
        if not found:
            raise ValueError(f"No street path from {start} to {goal}")
        path = []
        node = goal
        while node != start:
            path.append(node)
            node = parents[node]
        path.reverse()
        return path

    def plan_route(self, start, target):
        """Plan a route from ``start`` to ``target`` along streets.

        If the target is a cell centre, the route enters the cell from the
        street below it (the "directly below" special case) so the rider never
        cuts across a block.

        Args:
            start: Current position ``(x, y)``.
            target: Destination ``(x, y)``; usually a cell centre.

        Returns:
            list[tuple[int, int]]: Ordered waypoints ending at ``target``.

        Raises:
            ValueError: If coordinates are outside the map.
        """
        start = (int(start[0]), int(start[1]))
        target = (int(target[0]), int(target[1]))
        if not self.grid.is_in_bounds(*start) or not self.grid.is_in_bounds(*target):
            raise ValueError(f"Coordinates out of map bounds: {start} -> {target}")
        if start == target:
            return []

        route = []
        current = start
        if not self.grid.is_road(*current):
            current = self.snap_to_road(*current)
            route.append(current)

        tx, ty = target
        if self.grid.is_cell_center(tx, ty):
            corner = (tx - HALF_CELL, ty - HALF_CELL)
            route.extend(self.shortest_street_path(current, corner))
            route.append((tx, ty - HALF_CELL))
            route.append((tx, ty))
        else:
            route.extend(self.shortest_street_path(current, target))
        return route


def route_length(points):
    """Return the total Manhattan length of a polyline of waypoints.

    Args:
        points: Ordered list of ``(x, y)`` points.

    Returns:
        int: Sum of segment lengths.
    """
    total = 0
    previous = None
    for point in points:
        if previous is not None:
            total += manhattan(previous, point)
        previous = point
    return total
