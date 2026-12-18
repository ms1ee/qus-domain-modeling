"""Grid-based path planning for riders.

The map is an 800x800 coordinate system divided into 100x100 cells.
Streets run along grid lines (x or y is a multiple of 100). Restaurant
and customer locations sit on street intersections (both coordinates are
multiples of 100). Riders always travel along streets, using right-angle
turns only.
"""

import logging

GRID_SIZE = 800
CELL_SIZE = 100

logger = logging.getLogger(__name__)


class PathPlanner:
    """Plans right-angle routes along the street grid.

    Attributes:
        grid_size (int): Full map side length in coordinate units.
        cell_size (int): Side length of one grid cell in coordinate units.
    """

    def __init__(self, grid_size: int = GRID_SIZE, cell_size: int = CELL_SIZE):
        """Create a planner for a grid of the given size.

        Args:
            grid_size: Map side length in coordinate units.
            cell_size: Grid cell side length in coordinate units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size

    def is_on_road(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line) inside the map.

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        if not (0 <= x <= self.grid_size and 0 <= y <= self.grid_size):
            return False
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True if the point is a street intersection (restaurant/customer spot).

        Args:
            x: X coordinate.
            y: Y coordinate.
        """
        return x % self.cell_size == 0 and y % self.cell_size == 0

    def default_spawn(self, index: int) -> tuple:
        """Return a starting road position for the rider with the given index.

        Riders start in the middle of blocks on the left-most vertical street,
        spread over the available rows so that they do not overlap initially.

        Args:
            index: Zero-based rider index used to spread spawn points.

        Returns:
            Tuple ``(x, y)`` of a road point.
        """
        cols = self.grid_size // self.cell_size
        return (0, self.cell_size // 2 + self.cell_size * (index % cols))

    def plan(self, start: tuple, end: tuple) -> list:
        """Compute the waypoints from ``start`` to ``end`` along streets.

        Straight-line movement is used when both points share a coordinate
        (the rider is directly above/below or left/right of the target). Otherwise
        a single right-angle corner is used. The corner is chosen so that the
        first leg follows the street the rider is currently on.

        Args:
            start: Current ``(x, y)`` position.
            end: Target ``(x, y)`` position (an intersection).

        Returns:
            List of waypoints in travel order; the last element is ``end``.
            Empty if ``start`` equals ``end``.
        """
        sx, sy = start
        ex, ey = end
        if (sx, sy) == (ex, ey):
            return []
        if sx == ex or sy == ey:
            # Directly above/below or left/right: straight along a street.
            return [(ex, ey)]
        if sx % self.cell_size == 0:
            corner = (sx, ey)
        else:
            if sy % self.cell_size != 0:
                logger.warning("Planning from off-road position (%s, %s)", sx, sy)
            corner = (ex, sy)
        return [corner, (ex, ey)]

    def route_points(self, start: tuple, stops: list) -> list:
        """Build the full polyline from ``start`` through every stop in order.

        Args:
            start: Starting ``(x, y)`` position.
            stops: Ordered list of ``(x, y)`` destinations.

        Returns:
            List of points starting with ``start``.
        """
        points = [tuple(start)]
        current = tuple(start)
        for stop in stops:
            stop = tuple(stop)
            points.extend(self.plan(current, stop))
            current = stop
        return points

    @staticmethod
    def route_length(points: list) -> int:
        """Return the total Manhattan length of a polyline.

        Args:
            points: List of ``(x, y)`` points.
        """
        total = 0
        for (x0, y0), (x1, y1) in zip(points, points[1:]):
            total += abs(x1 - x0) + abs(y1 - y0)
        return total
