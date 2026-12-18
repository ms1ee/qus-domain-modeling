"""Grid-based path planning for riders.

The map is an 800x800 unit plane divided into 100x100 unit cells. Streets are
the grid lines (coordinates that are multiples of 100). A rider may only move
along a street: horizontal moves require y to lie on a grid line and vertical
moves require x to lie on a grid line. Turns happen at intersections.
"""

from typing import Iterable, List, Sequence, Tuple

Point = Tuple[int, int]


def manhattan(a: Point, b: Point) -> int:
    """Return the Manhattan distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def route_length(route: Sequence[Point]) -> int:
    """Return the total Manhattan length of a polyline of points."""
    return sum(manhattan(p, q) for p, q in zip(route, route[1:]))


class PathPlanner:
    """Computes street-following moves and routes between map points."""

    def __init__(self, cell_size: int = 100, map_size: int = 800) -> None:
        """Create a planner.

        Args:
            cell_size: Size of one grid cell in map units.
            map_size: Width/height of the map in map units.

        Raises:
            ValueError: If either size is not positive.
        """
        if cell_size <= 0 or map_size <= 0:
            raise ValueError("cell_size and map_size must be positive")
        self.cell_size = cell_size
        self.map_size = map_size

    def is_street_point(self, x: int, y: int) -> bool:
        """Return True if the point lies on a street (grid line)."""
        return x % self.cell_size == 0 or y % self.cell_size == 0

    def is_intersection(self, x: int, y: int) -> bool:
        """Return True if the point is a street intersection."""
        return x % self.cell_size == 0 and y % self.cell_size == 0

    @staticmethod
    def _toward(value: int, target: int, speed: int) -> int:
        """Move a single coordinate toward the target by at most speed."""
        delta = target - value
        if delta > 0:
            return value + min(delta, speed)
        if delta < 0:
            return value - min(-delta, speed)
        return value

    def candidate_moves(self, x: int, y: int, tx: int, ty: int,
                        speed: int) -> List[Point]:
        """Return the ordered list of legal next positions toward a target.

        Street priority: horizontal movement is only legal while y lies on a
        grid line, and vertical movement only while x lies on a grid line.
        Horizontal movement is preferred at intersections. When the rider is
        directly above or below (or beside) the target, only the straight
        movement is produced (special case).

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance covered in one tick.

        Returns:
            A list of (x, y) positions in order of preference; empty only if
            the rider is already at the target.
        """
        cs = self.cell_size
        moves: List[Point] = []
        if x != tx and y % cs == 0:
            moves.append((self._toward(x, tx, speed), y))
        if y != ty and x % cs == 0:
            moves.append((x, self._toward(y, ty, speed)))
        if not moves:
            # Off-street fallback so that a rider can never get permanently stuck.
            if x != tx:
                moves.append((self._toward(x, tx, speed), y))
            if y != ty:
                moves.append((x, self._toward(y, ty, speed)))
        return moves

    def plan_path(self, start: Point, target: Point) -> List[Point]:
        """Return corner waypoints of a street-following path start -> target.

        The path follows the street the rider is on first, then turns once at
        the intersection that lies on the target's grid line.

        Args:
            start: Starting point.
            target: Destination point.

        Returns:
            Ordered list of waypoints, beginning with start and ending with target.
        """
        sx, sy = start
        tx, ty = target
        cs = self.cell_size
        if sx == tx or sy == ty:
            corners: List[Point] = []
        elif sy % cs == 0:
            corners = [(tx, sy)]
        elif sx % cs == 0:
            corners = [(sx, ty)]
        else:
            corners = [(tx, sy)]
        path: List[Point] = [start]
        for point in corners + [target]:
            if point != path[-1]:
                path.append(point)
        return path

    def plan_route(self, start: Point, stops: Iterable[Point]) -> List[Point]:
        """Return a continuous route visiting the stops in order.

        Used for multi-destination paths (for example rider -> restaurant ->
        customer) so that the route is a single connected polyline.

        Args:
            start: Starting point.
            stops: Ordered destinations.

        Returns:
            Connected list of waypoints beginning with start.
        """
        route: List[Point] = [start]
        current = start
        for stop in stops:
            segment = self.plan_path(current, stop)
            route.extend(segment[1:])
            current = stop
        return route

    @staticmethod
    def nearest_first(start: Point, points: Iterable[Point]) -> List[Point]:
        """Order points greedily by nearest-neighbour Manhattan distance.

        Args:
            start: Starting point.
            points: Points to order.

        Returns:
            The points sorted in greedy visiting order.
        """
        remaining = list(points)
        ordered: List[Point] = []
        current = start
        while remaining:
            nxt = min(remaining, key=lambda p: manhattan(current, p))
            ordered.append(nxt)
            remaining.remove(nxt)
            current = nxt
        return ordered
