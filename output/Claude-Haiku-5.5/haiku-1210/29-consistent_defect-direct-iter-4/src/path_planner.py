"""Grid-based path planning for riders.

Riders only travel along streets. Every grid line (x or y a multiple of
100) is a street, so a rider moves horizontally or vertically along these
lines and turns at right angles at intersections.
"""

import config

CELL = config.CELL_SIZE


class PathPlanner:
    """Pathfinding helper with street preference and special-case handling."""

    @staticmethod
    def is_on_street(x, y):
        """Return True if the point lies on a grid line (street)."""
        return x % CELL == 0 or y % CELL == 0

    @staticmethod
    def is_aligned(x, y, tx, ty):
        """Return True when the rider is directly above/below or beside the target.

        This is the special case where the route is a single straight segment.
        """
        return x == tx or y == ty

    @staticmethod
    def snap_to_grid_line(value):
        """Snap a coordinate to the nearest grid line within the map bounds."""
        snapped = int(round(value / CELL)) * CELL
        return max(0, min(config.MAP_SIZE, snapped))

    @classmethod
    def next_waypoint(cls, x, y, tx, ty):
        """Return the next corner the rider should head towards.

        Priority is given to streets: if the rider is on a horizontal street
        it moves horizontally first, otherwise vertically. A rider that is
        off-street (should not normally happen) first snaps to a street.

        Args:
            x, y: Current position.
            tx, ty: Target position (grid line intersection).

        Returns:
            (x, y) tuple of the next waypoint. Always axis-aligned with the
            current position.
        """
        if y % CELL == 0:
            if x != tx:
                return (tx, y)
            return (tx, ty)
        if x % CELL == 0:
            if y != ty:
                return (x, ty)
            return (tx, ty)
        # Off-street: snap vertically onto the nearest horizontal street.
        return (x, cls.snap_to_grid_line(y))

    @classmethod
    def step(cls, x, y, tx, ty, speed):
        """Move up to ``speed`` units along the street network towards the target.

        Args:
            x, y: Current position.
            tx, ty: Target position.
            speed: Maximum distance travelled this tick.

        Returns:
            Tuple (new_x, new_y, distance_moved).
        """
        remaining = speed
        moved = 0
        while remaining > 0 and (x, y) != (tx, ty):
            nx, ny = cls.next_waypoint(x, y, tx, ty)
            if nx != x:
                seg = min(remaining, abs(nx - x))
                x += seg if nx > x else -seg
            elif ny != y:
                seg = min(remaining, abs(ny - y))
                y += seg if ny > y else -seg
            else:
                break
            remaining -= seg
            moved += seg
        return x, y, moved

    @classmethod
    def plan_route(cls, x, y, tx, ty):
        """Return the list of corner waypoints from (x, y) to (tx, ty).

        Args:
            x, y: Start position.
            tx, ty: Target position.

        Returns:
            List of (x, y) tuples beginning with the start position.
        """
        points = [(x, y)]
        current = (x, y)
        guard = 0
        while current != (tx, ty) and guard < 1000:
            nxt = cls.next_waypoint(current[0], current[1], tx, ty)
            if nxt == current:
                break
            points.append(nxt)
            current = nxt
            guard += 1
        return points
