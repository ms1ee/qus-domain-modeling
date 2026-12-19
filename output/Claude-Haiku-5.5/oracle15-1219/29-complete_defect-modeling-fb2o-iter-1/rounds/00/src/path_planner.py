"""Grid-based path planning for the 800x800 dispatch map.

The map is an 8x8 grid of 100x100 unit cells. Each cell is represented by
its centre point, e.g. cell (0, 0) has centre (50, 50). The street network
runs through these cell centres: every horizontal street is a line with
``y % 100 == 50`` and every vertical street is a line with ``x % 100 == 50``.
Every cell centre is therefore an intersection of two streets, and all
routes are axis-aligned right-angle paths along streets.
"""

MAP_SIZE = 800
CELL_SIZE = 100
GRID_SIZE = MAP_SIZE // CELL_SIZE
CELL_HALF = CELL_SIZE // 2


def clamp_coordinate(value):
    """Clamp a coordinate into the valid map range ``[0, MAP_SIZE]``.

    Args:
        value: Integer coordinate.

    Returns:
        The clamped coordinate.
    """
    return min(max(int(value), 0), MAP_SIZE)


def cell_index(coord):
    """Return the grid index (0-7) of the cell containing ``coord``.

    Coordinates equal to ``MAP_SIZE`` belong to the last cell.

    Args:
        coord: Integer coordinate in ``[0, MAP_SIZE]``.

    Returns:
        Integer grid index in ``[0, GRID_SIZE - 1]``.
    """
    return min(max(int(coord), 0), MAP_SIZE - 1) // CELL_SIZE


def cell_center(coord):
    """Convert a raw coordinate into the centre of its grid cell.

    Implements ``center = (grid // 100) * 100 + 50``.

    Args:
        coord: Integer coordinate in ``[0, MAP_SIZE]``.

    Returns:
        Integer centre coordinate of the cell.
    """
    return cell_index(coord) * CELL_SIZE + CELL_HALF


def is_street_line(value):
    """Return True when a coordinate lies on a street line.

    Args:
        value: One coordinate (x or y).

    Returns:
        True if the coordinate is a street centre line.
    """
    return int(value) % CELL_SIZE == CELL_HALF


def manhattan(a, b):
    """Return the Manhattan distance between two points.

    Args:
        a: Tuple ``(x, y)``.
        b: Tuple ``(x, y)``.

    Returns:
        Integer distance ``|ax - bx| + |ay - by|``.
    """
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Plans right-angle routes along the street network.

    Attributes:
        grid_size: Number of cells per side (8).
        cell_size: Side length of one cell in map units (100).
    """

    def __init__(self, grid_size=GRID_SIZE, cell_size=CELL_SIZE):
        """Create a planner for the given grid.

        Args:
            grid_size: Number of cells per side.
            cell_size: Size of one cell in map units.
        """
        self.grid_size = grid_size
        self.cell_size = cell_size

    def is_street(self, x, y):
        """Return True if the point lies on any street line.

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when x or y aligns with a street.
        """
        return is_street_line(x) or is_street_line(y)

    def is_intersection(self, x, y):
        """Return True if the point is a street intersection (cell centre).

        Args:
            x: X coordinate.
            y: Y coordinate.

        Returns:
            True when both coordinates lie on street lines.
        """
        return is_street_line(x) and is_street_line(y)

    def plan_route(self, start, goal):
        """Compute waypoints from ``start`` to ``goal`` along streets.

        Rules:
        * A goal directly above/below or beside the start is reached by a
          straight segment (special case).
        * Otherwise the rider keeps travelling along the street it is
          currently on (prioritising streets) and turns once at a right
          angle at the intersection that lies on that street.

        Args:
            start: Tuple ``(x, y)`` of the current position.
            goal: Tuple ``(x, y)`` of the destination (cell centre).

        Returns:
            List of waypoints ending with ``goal``. The list is never empty.
        """
        sx, sy = start
        gx, gy = goal
        if sx == gx or sy == gy:
            return [(gx, gy)]
        if is_street_line(sy):
            corner = (gx, sy)
        else:
            corner = (sx, gy)
        return [corner, (gx, gy)]

    def route_length(self, start, waypoints):
        """Return the total travelled distance for a chain of waypoints.

        Args:
            start: Tuple ``(x, y)`` where the chain begins.
            waypoints: Sequence of ``(x, y)`` points visited in order.

        Returns:
            Total Manhattan length of the chain.
        """
        total = 0
        current = start
        for point in waypoints:
            total += manhattan(current, point)
            current = point
        return total
