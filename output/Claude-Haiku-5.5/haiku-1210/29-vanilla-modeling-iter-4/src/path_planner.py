"""Grid-based path planning for riders on the 8x8 street grid.

The map is an 800x800 coordinate system divided into 8x8 cells of 100x100
units. Lines whose coordinate is a multiple of 100 are streets. Restaurants
and customers sit at cell centres (e.g. 50, 150, ...). Routes prefer
right-angle paths whose segments run along streets.
"""

from typing import Iterable, List, Sequence, Tuple

Point = Tuple[int, int]


class GridMap:
    """Describes the geometry of the simulated city grid.

    Attributes:
        map_size: Width and height of the coordinate system (800).
        cell_size: Size of one grid cell (100).
        grid_dimension: Number of cells per row/column (8).
    """

    def __init__(self, map_size: int = 800, cell_size: int = 100) -> None:
        if map_size <= 0 or cell_size <= 0 or map_size % cell_size != 0:
            raise ValueError("map_size must be a positive multiple of cell_size")
        self.map_size = map_size
        self.cell_size = cell_size
        self.grid_dimension = map_size // cell_size

    def is_valid_point(self, x: int, y: int) -> bool:
        """Return True if both coordinates lie within ``[0, map_size]``."""
        return 0 <= x <= self.map_size and 0 <= y <= self.map_size

    def is_street_point(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def cell_center(self, value: int) -> int:
        """Return the cell-centre coordinate for a raw coordinate.

        Implements ``center = (value // 100) * 100 + 50`` with the upper
        boundary (800) clamped into the last cell.
        """
        cell = min(value // self.cell_size, self.grid_dimension - 1)
        return cell * self.cell_size + self.cell_size // 2


class PathPlanner:
    """Computes axis-aligned routes and advances riders along them."""

    def __init__(self, grid: GridMap = None) -> None:
        self.grid = grid if grid is not None else GridMap()

    def build_segment(self, start: Point, target: Point) -> List[Point]:
        """Build waypoints from ``start`` to ``target`` using right-angle moves.

        If the two points share an x or y coordinate, a straight line is used.
        Otherwise two candidate corners are considered; the corner whose two
        segments run along the most streets is preferred (ties go to the
        horizontal-first option).

        Returns:
            A list of waypoints ending with ``target``. Each consecutive pair
            of points (starting at ``start``) is axis-aligned.
        """
        sx, sy = start
        tx, ty = target
        if sx == tx or sy == ty:
            return [target]
        cell = self.grid.cell_size
        score_h = int(sy % cell == 0) + int(tx % cell == 0)
        score_v = int(sx % cell == 0) + int(ty % cell == 0)
        corner = (tx, sy) if score_h >= score_v else (sx, ty)
        return [corner, target]

    def build_route(self, start: Point, stops: Iterable[Point]) -> List[Point]:
        """Build a continuous route visiting ``stops`` in order.

        This is used for the multi-destination path: rider position -> restaurant
        -> customer. Returns all waypoints, excluding ``start`` itself.
        """
        waypoints: List[Point] = []
        current = start
        for stop in stops:
            waypoints.extend(self.build_segment(current, stop))
            current = stop
        return waypoints

    @staticmethod
    def route_length(start: Point, waypoints: Sequence[Point]) -> float:
        """Return the total travelled distance along axis-aligned waypoints."""
        total = 0.0
        cx, cy = start
        for wx, wy in waypoints:
            total += abs(wx - cx) + abs(wy - cy)
            cx, cy = wx, wy
        return total

    @staticmethod
    def is_directly_above_or_below(position: Point, target: Point) -> bool:
        """Return True when the rider shares the target's x but not its y.

        This is the "special case" in which the rider moves purely vertically.
        """
        return position[0] == target[0] and position[1] != target[1]

    @staticmethod
    def advance(position: Point, path: Sequence[Point], budget: int) -> Tuple[Point, List[Point]]:
        """Move along ``path`` by at most ``budget`` units.

        Args:
            position: Current (x, y) position.
            path: Remaining waypoints (each segment axis-aligned).
            budget: Maximum distance to travel this tick.

        Returns:
            A tuple ``(new_position, remaining_waypoints)``. Reached waypoints
            are removed from the remaining list.
        """
        x, y = position
        remaining = list(path)
        while budget > 0 and remaining:
            tx, ty = remaining[0]
            dx = tx - x
            dy = ty - y
            dist = abs(dx) + abs(dy)
            if dist == 0:
                remaining.pop(0)
                continue
            if dist <= budget:
                x, y = tx, ty
                budget -= dist
                remaining.pop(0)
            elif dx != 0:
                step = min(abs(dx), budget)
                x += step if dx > 0 else -step
                budget -= step
            else:
                step = min(abs(dy), budget)
                y += step if dy > 0 else -step
                budget -= step
        return (x, y), remaining
