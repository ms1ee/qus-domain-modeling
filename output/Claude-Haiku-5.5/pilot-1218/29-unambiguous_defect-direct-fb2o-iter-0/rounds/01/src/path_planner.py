"""Grid-based path planning on the street network.

The map is sampled on a lattice with a 50-unit step. Lattice points whose x
or y coordinate is a multiple of 100 lie on streets. The remaining lattice
points are cell centres (restaurants and customers). Riders may only traverse
street points; a location point may only be entered as the final destination.
Neighbour ordering prefers moves that reduce the remaining distance, which
yields straight runs whenever the target is directly above or below (or left
or right of) the current point.
"""

from collections import deque

from settings import CELL_SIZE, LATTICE_STEP, MAP_SIZE

_BASE_MOVES = (
    (LATTICE_STEP, 0),
    (-LATTICE_STEP, 0),
    (0, LATTICE_STEP),
    (0, -LATTICE_STEP),
)


def snap_to_lattice(value):
    """Round a coordinate to the nearest lattice value and clamp to the map.

    Args:
        value: Numeric coordinate (any real number).

    Returns:
        int: Lattice coordinate in the range 0..MAP_SIZE.
    """
    snapped = int(round(float(value) / LATTICE_STEP)) * LATTICE_STEP
    return min(max(snapped, 0), MAP_SIZE)


def is_street_point(x, y):
    """Return True if the point lies on a street (road).

    A point is on a street when its x or y coordinate is a multiple of 100.
    """
    return x % CELL_SIZE == 0 or y % CELL_SIZE == 0


def is_location_point(x, y):
    """Return True if the point is a cell centre (restaurant/customer spot)."""
    return not is_street_point(x, y)


def manhattan(a, b):
    """Return the Manhattan distance between two (x, y) points."""
    return abs(a[0] - b[0]) + abs(a[1] - b[1])


class PathPlanner:
    """Plans street-following routes between two points on the map."""

    def plan(self, start, goal):
        """Compute a shortest street route from ``start`` to ``goal``.

        Args:
            start: (x, y) starting point (normally a road point).
            goal: (x, y) destination (a restaurant or customer centre).

        Returns:
            list[tuple[int, int]]: Waypoints after ``start`` up to and
            including ``goal``. An empty list means the rider is already at
            the goal. ``None`` means the goal is unreachable.
        """
        s = (snap_to_lattice(start[0]), snap_to_lattice(start[1]))
        g = (snap_to_lattice(goal[0]), snap_to_lattice(goal[1]))
        if s == g:
            return []

        came_from = {s: None}
        queue = deque([s])
        while queue:
            current = queue.popleft()
            if current == g:
                break
            for nxt in self._ordered_neighbors(current, g):
                if nxt in came_from:
                    continue
                # Only streets may be traversed; the goal is the only
                # location point that may be entered.
                if nxt != g and not is_street_point(nxt[0], nxt[1]):
                    continue
                came_from[nxt] = current
                queue.append(nxt)

        if g not in came_from:
            return None

        path = []
        node = g
        while node != s:
            path.append(node)
            node = came_from[node]
        path.reverse()
        return path

    def distance_units(self, start, goal):
        """Return the road distance in map units, or None if unreachable."""
        path = self.plan(start, goal)
        if path is None:
            return None
        return len(path) * LATTICE_STEP

    @staticmethod
    def _ordered_neighbors(point, goal):
        """Return in-bounds neighbours ordered by proximity to ``goal``."""
        x, y = point
        candidates = []
        for dx, dy in _BASE_MOVES:
            nx, ny = x + dx, y + dy
            if 0 <= nx <= MAP_SIZE and 0 <= ny <= MAP_SIZE:
                candidates.append((nx, ny))
        candidates.sort(key=lambda p: manhattan(p, goal))
        return candidates
