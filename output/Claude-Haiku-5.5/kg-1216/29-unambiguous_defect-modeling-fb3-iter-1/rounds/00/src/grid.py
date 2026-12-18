"""Grid coordinate system and grid-based path planning.

The city is an 800x800 unit map divided into an 8x8 grid of 100x100 cells.
Roads (streets) lie on grid lines: points where ``x % 100 == 0`` or
``y % 100 == 0``. Intersections are points where both coordinates are
multiples of 100. Restaurants and customers sit at cell centers
(``x % 100 == 50``) and are served from the intersection at the lower-left
corner of their cell.
"""

from collections import deque

MAP_SIZE = 800
CELL_SIZE = 100
GRID_DIM = 8
CELL_HALF = CELL_SIZE // 2
COORD_MIN = 0
COORD_MAX = MAP_SIZE


def is_valid_coordinate(value):
    """Return True if ``value`` is an integer within the map bounds.

    Args:
        value: Candidate coordinate.

    Returns:
        bool: True when the value is an int in ``[0, 800]``.
    """
    return (
        isinstance(value, int)
        and not isinstance(value, bool)
        and COORD_MIN <= value <= COORD_MAX
    )


def cell_index(value):
    """Return the grid cell index (0-7) containing a coordinate.

    Out-of-range values (such as 800) are clamped to the nearest valid cell.

    Args:
        value: Coordinate along one axis.

    Returns:
        int: Cell index between 0 and ``GRID_DIM - 1``.
    """
    index = int(value) // CELL_SIZE
    return max(0, min(GRID_DIM - 1, index))


def to_cell_center(x, y):
    """Convert input coordinates to the center of their grid cell.

    Implements ``center_x = (grid_x // 100) * 100 + 50``.

    Args:
        x: Input x coordinate.
        y: Input y coordinate.

    Returns:
        tuple[int, int]: Center point of the containing cell.
    """
    return (cell_index(x) * CELL_SIZE + CELL_HALF,
            cell_index(y) * CELL_SIZE + CELL_HALF)


def access_point(x, y):
    """Return the street intersection used to serve a location.

    Args:
        x: x coordinate of a location (usually a cell center).
        y: y coordinate of a location (usually a cell center).

    Returns:
        tuple[int, int]: Lower-left corner intersection of the cell.
    """
    return (cell_index(x) * CELL_SIZE, cell_index(y) * CELL_SIZE)


def is_road(x, y):
    """Return True if the point lies on a street grid line."""
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_intersection(x, y):
    """Return True if the point is a street intersection."""
    return x % CELL_SIZE == 0 and y % CELL_SIZE == 0


def nearest_intersection(x, y):
    """Snap a point to the nearest street intersection inside the map."""
    snap_x = max(0, min(MAP_SIZE, ((int(x) + CELL_HALF) // CELL_SIZE) * CELL_SIZE))
    snap_y = max(0, min(MAP_SIZE, ((int(y) + CELL_HALF) // CELL_SIZE) * CELL_SIZE))
    return (snap_x, snap_y)


def manhattan(a, b):
    """Return the Manhattan (street) distance between two points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


def intersections():
    """Return every street intersection on the map as a list of tuples."""
    steps = range(GRID_DIM + 1)
    return [(i * CELL_SIZE, j * CELL_SIZE) for i in steps for j in steps]


class PathPlanner:
    """Grid-based path planner that moves only along streets.

    The planner searches the intersection graph with breadth-first search.
    Every edge connects two adjacent intersections along a street, so the
    resulting routes use straight segments joined by right-angle turns. The
    search is deterministic, which keeps routes reproducible.

    Attributes:
        algorithm (str): Name of the search algorithm in use.
        prefer_streets (bool): Whether routes are restricted to streets.
    """

    def __init__(self):
        self.algorithm = "bfs"
        self.prefer_streets = True

    @staticmethod
    def _snap(point):
        """Return ``point`` if it is an intersection, otherwise snap it."""
        x, y = point
        if is_intersection(x, y):
            return (int(x), int(y))
        return nearest_intersection(x, y)

    @staticmethod
    def _neighbors(node):
        """Yield street-adjacent intersections of ``node``."""
        x, y = node
        for dx, dy in ((CELL_SIZE, 0), (-CELL_SIZE, 0), (0, CELL_SIZE), (0, -CELL_SIZE)):
            nx, ny = x + dx, y + dy
            if COORD_MIN <= nx <= COORD_MAX and COORD_MIN <= ny <= COORD_MAX:
                yield (nx, ny)

    def shortest_path(self, start, goal):
        """Compute the shortest street path between two points.

        Args:
            start: Starting point (snapped to an intersection if needed).
            goal: Destination point (snapped to an intersection if needed).

        Returns:
            list[tuple[int, int]]: Intersections from ``start`` to ``goal``,
            both included. A single-element list is returned when the start
            and goal coincide.

        Raises:
            ValueError: If the goal cannot be reached (should not happen on
                the standard map).
        """
        source = self._snap(start)
        target = self._snap(goal)
        if source == target:
            return [source]
        parents = {source: None}
        queue = deque([source])
        while queue:
            node = queue.popleft()
            if node == target:
                break
            for nxt in self._neighbors(node):
                if nxt not in parents:
                    parents[nxt] = node
                    queue.append(nxt)
        if target not in parents:
            raise ValueError(f"No street path from {source} to {target}")
        path = []
        node = target
        while node is not None:
            path.append(node)
            node = parents[node]
        path.reverse()
        return path

    def route_through(self, points):
        """Build a continuous route visiting ``points`` in order.

        Args:
            points: Sequence of points, e.g. rider position, restaurant
                access point and customer access point.

        Returns:
            list[tuple[int, int]]: Combined route without duplicated joints.
        """
        if not points:
            return []
        path = [self._snap(points[0])]
        for point in points[1:]:
            leg = self.shortest_path(path[-1], point)
            path.extend(leg[1:])
        return path

    @staticmethod
    def path_length(path):
        """Return the total street length of a path in map units."""
        return sum(manhattan(a, b) for a, b in zip(path, path[1:]))
