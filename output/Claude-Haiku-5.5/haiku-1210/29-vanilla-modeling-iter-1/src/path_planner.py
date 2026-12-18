"""Grid map and path planning utilities.

The map is an 800x800 coordinate system divided into an 8x8 grid of
100x100 cells. Lines whose x or y coordinate is a multiple of 100 are
streets. Restaurants and customers are located at cell centers.
"""

import config


class GridMap:
    """Describes the 8x8 grid that backs the 800x800 coordinate system."""

    def __init__(self, map_size=config.MAP_SIZE,
                 cell_size=config.CELL_SIZE,
                 grid_dimension=config.GRID_DIMENSION):
        """Create a grid map description.

        Args:
            map_size: Width and height of the coordinate system.
            cell_size: Side length of one grid cell.
            grid_dimension: Number of cells per row and column.
        """
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = grid_dimension

    def cell_index(self, value):
        """Return the grid cell index for one coordinate, clamped to the grid.

        Args:
            value: Coordinate value (0-800). The value 800 maps to the last cell.

        Returns:
            int: Cell index in the range 0..grid_dimension-1.
        """
        index = int(value) // self.cell_size
        return min(max(index, 0), self.grid_dimension - 1)

    def cell_center(self, x, y):
        """Convert a coordinate to the center point of its grid cell.

        Implements ``center_x = (grid_x // 100) * 100 + 50``.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            tuple: ``(center_x, center_y)``.
        """
        half = self.cell_size // 2
        center_x = self.cell_index(x) * self.cell_size + half
        center_y = self.cell_index(y) * self.cell_size + half
        return center_x, center_y

    def is_valid(self, x, y):
        """Check whether a point lies inside the map.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            bool: True when both coordinates are within 0..map_size.
        """
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_street_line(self, value):
        """Check whether a fixed coordinate lies on a street grid line.

        Args:
            value: The fixed coordinate of a street (x or y).

        Returns:
            bool: True when the value is a multiple of the cell size.
        """
        return int(value) % self.cell_size == 0


class PathPlanner:
    """Grid-based pathfinding that prefers movement along streets."""

    def __init__(self, grid=None):
        """Create a planner bound to a grid map.

        Args:
            grid: GridMap instance; a default map is created when omitted.
        """
        self.grid = grid or GridMap()

    def build_route(self, start, target):
        """Build an axis-aligned route from start to target.

        Two candidate L-shaped routes are considered: horizontal-first and
        vertical-first. The route whose legs run along street lines is
        preferred (street priority). A straight route is returned when start
        and target share a row or column (special case: directly above or
        below the target).

        Args:
            start: ``(x, y)`` of the current position.
            target: ``(x, y)`` of the destination.

        Returns:
            list[tuple]: Waypoints to visit in order, ending with the target.
            Empty when already at the target.
        """
        sx, sy = start
        tx, ty = target
        if (sx, sy) == (tx, ty):
            return []
        if sx == tx or sy == ty:
            return [(tx, ty)]
        corner_h = (tx, sy)
        corner_v = (sx, ty)
        score_h = (self.grid.is_street_line(sy) + self.grid.is_street_line(tx))
        score_v = (self.grid.is_street_line(sx) + self.grid.is_street_line(ty))
        if score_v > score_h:
            return [corner_v, (tx, ty)]
        return [corner_h, (tx, ty)]

    def advance(self, x, y, route, speed):
        """Move along a route by up to ``speed`` units (one tick).

        Movement is Manhattan-based: along x first, then y, within each leg.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            route: Remaining waypoints (list of tuples).
            speed: Maximum distance covered in this tick.

        Returns:
            tuple: ``(new_x, new_y, remaining_route)``.
        """
        remaining = int(speed)
        pending = list(route)
        while remaining > 0 and pending:
            wx, wy = pending[0]
            dx, dy = wx - x, wy - y
            dist = abs(dx) + abs(dy)
            if dist <= remaining:
                x, y = wx, wy
                remaining -= dist
                pending.pop(0)
                continue
            step_x = min(abs(dx), remaining)
            if step_x:
                x += step_x if dx > 0 else -step_x
                remaining -= step_x
            step_y = min(abs(dy), remaining)
            if step_y:
                y += step_y if dy > 0 else -step_y
                remaining -= step_y
            break
        return x, y, pending

    @staticmethod
    def route_length(start, route):
        """Return the total Manhattan length of a waypoint sequence.

        Args:
            start: Starting ``(x, y)``.
            route: Waypoints to visit in order.

        Returns:
            int: Total travelled distance in map units.
        """
        total = 0
        x, y = start
        for wx, wy in route:
            total += abs(wx - x) + abs(wy - y)
            x, y = wx, wy
        return total

    def expand_points(self, start, route):
        """Expand waypoints into dense points for map drawing.

        Args:
            start: Starting ``(x, y)``.
            route: Waypoints to visit in order.

        Returns:
            list[tuple]: Points along the route, excluding the start point.
        """
        step = self.grid.cell_size // 2
        points = []
        x, y = start
        for wx, wy in route:
            while (x, y) != (wx, wy):
                dx, dy = wx - x, wy - y
                if dx:
                    move = min(abs(dx), step)
                    x += move if dx > 0 else -move
                else:
                    move = min(abs(dy), step)
                    y += move if dy > 0 else -move
                points.append((x, y))
        return points


DEFAULT_GRID = GridMap()
DEFAULT_PLANNER = PathPlanner(DEFAULT_GRID)
