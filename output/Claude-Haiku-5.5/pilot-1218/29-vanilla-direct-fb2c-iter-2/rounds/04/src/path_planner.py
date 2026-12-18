"""Grid-based path planning for riders.

Routes are built from axis-aligned legs only, so every rider moves horizontally
or vertically. Following §2.4, the planner prioritises movement along streets
(grid lines where x or y is a multiple of 100):

* a leg whose fixed coordinate lies on a street costs no "off-street" distance;
* the planner evaluates the direct route and several routes that pass through
  nearby street intersections or street snap points, and picks the route with
  the least off-street travel, breaking ties by total travelled distance.

Riders move independently and never block each other, which means the planner
cannot create waiting cycles; this is how deadlocks are avoided.
"""

from config import CELL_SIZE, MAP_SIZE


def _floor_street(value: int) -> int:
    """Largest street line (multiple of 100) not greater than ``value``."""
    return max(0, min(MAP_SIZE, (int(value) // CELL_SIZE) * CELL_SIZE))


def _ceil_street(value: int) -> int:
    """Smallest street line (multiple of 100) not less than ``value``."""
    floor = _floor_street(value)
    if floor == value:
        return floor
    return min(MAP_SIZE, floor + CELL_SIZE)


def _leg_off_street(a, b) -> int:
    """Length of an axis-aligned leg that is not running along a street.

    Args:
        a: Start point ``(x, y)``.
        b: End point ``(x, y)``; must share x or y with ``a``.

    Returns:
        int: 0 if the leg lies on a grid line, otherwise its length.
    """
    if a == b:
        return 0
    if a[1] == b[1]:  # horizontal leg along y = a[1]
        return 0 if a[1] % CELL_SIZE == 0 else abs(b[0] - a[0])
    # vertical leg along x = a[0]
    return 0 if a[0] % CELL_SIZE == 0 else abs(b[1] - a[1])


def _segment(a, b) -> list:
    """Best single-corner (L-shaped) route from ``a`` to ``b``.

    Args:
        a: Start point.
        b: End point.

    Returns:
        list: Waypoints after ``a``, ending with ``b``. Empty if ``a == b``.
    """
    if a == b:
        return []
    if a[0] == b[0] or a[1] == b[1]:
        return [b]
    corner_h = (b[0], a[1])  # horizontal first
    corner_v = (a[0], b[1])  # vertical first
    off_h = _leg_off_street(a, corner_h) + _leg_off_street(corner_h, b)
    off_v = _leg_off_street(a, corner_v) + _leg_off_street(corner_v, b)
    corner = corner_v if off_v < off_h else corner_h
    return [corner, b]


def _evaluate(start, waypoints) -> tuple:
    """Score a waypoint route.

    Args:
        start: Starting point of the route.
        waypoints: Ordered waypoints (all legs axis-aligned).

    Returns:
        tuple: ``(off_street_length, total_length)``; smaller is better.
    """
    off = 0
    total = 0
    current = start
    for point in waypoints:
        off += _leg_off_street(current, point)
        total += abs(point[0] - current[0]) + abs(point[1] - current[1])
        current = point
    return (off, total)


class PathPlanner:
    """Stateless helper that produces waypoint lists for riders."""

    @staticmethod
    def is_special_case(start, goal) -> bool:
        """Return True when the rider is directly above/below or left/right of the target.

        Such targets are reached by a single straight-line movement.

        Args:
            start: Current position ``(x, y)``.
            goal: Target position ``(x, y)``.

        Returns:
            bool: True when the two points share an x or y coordinate.
        """
        return start[0] == goal[0] or start[1] == goal[1]

    @staticmethod
    def plan(start, goal) -> list:
        """Plan an axis-aligned waypoint route from ``start`` to ``goal``.

        Args:
            start: Current position ``(x, y)``.
            goal: Destination ``(x, y)``.

        Returns:
            list: Ordered waypoints ending with ``goal``. Empty when already there.
        """
        start = (int(start[0]), int(start[1]))
        goal = (int(goal[0]), int(goal[1]))
        if start == goal:
            return []
        if start[0] == goal[0] or start[1] == goal[1]:
            return [goal]

        sx, sy = start
        gx, gy = goal

        candidates = [_segment(start, goal)]

        # Street intersections and street snap points near the start and goal.
        xs = {_floor_street(sx), _ceil_street(sx), _floor_street(gx), _ceil_street(gx)}
        ys = {_floor_street(sy), _ceil_street(sy), _floor_street(gy), _ceil_street(gy)}
        vias = {(x, y) for x in xs for y in ys}
        vias |= {
            (sx, _floor_street(sy)), (sx, _ceil_street(sy)),
            (_floor_street(sx), sy), (_ceil_street(sx), sy),
            (gx, _floor_street(gy)), (gx, _ceil_street(gy)),
            (_floor_street(gx), gy), (_ceil_street(gx), gy),
        }
        for via in sorted(vias):
            if via in (start, goal):
                continue
            route = _segment(start, via) + _segment(via, goal)
            if route:
                candidates.append(route)

        best = None
        best_key = None
        for route in candidates:
            if not route:
                continue
            key = _evaluate(start, route)
            if best_key is None or key < best_key:
                best = route
                best_key = key
        return best if best is not None else [goal]
