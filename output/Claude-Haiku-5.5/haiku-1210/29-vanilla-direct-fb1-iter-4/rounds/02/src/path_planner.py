"""Grid-based path planning for riders on the 8x8 street grid.

Streets are the grid lines where x or y is a multiple of CELL_SIZE.
Restaurant and customer points are cell centres, so the final approach
leaves the street and reaches the centre along the cell's axis.

Deadlock and conflict handling: riders never wait for one another, so no
circular wait can form. Path conflicts are resolved by allowing riders to
share a point; each rider always advances toward its own target.
"""

import config


class PathPlanner:
    """Computes and steps rider movement along streets."""

    @staticmethod
    def is_road(x, y):
        """Return True if the point lies on a street (x or y on a grid line)."""
        size = config.CELL_SIZE
        return x % size == 0 or y % size == 0

    @staticmethod
    def is_intersection(x, y):
        """Return True if the point is a street intersection."""
        size = config.CELL_SIZE
        return x % size == 0 and y % size == 0

    @staticmethod
    def choose_axis(x, y, tx, ty):
        """Decide which axis to move along next.

        Preference order:
          1. Stay on a horizontal street (y on a grid line) while moving in x.
          2. Stay on a vertical street (x on a grid line) while moving in y.
          3. Otherwise move along x first.
        When the target is directly above/below (dx == 0) or directly
        left/right (dy == 0) the rider moves straight toward it.

        Returns:
            "x", "y", or None when already at the target.
        """
        dx = tx - x
        dy = ty - y
        size = config.CELL_SIZE
        if dx == 0 and dy == 0:
            return None
        if dx != 0 and (dy == 0 or y % size == 0):
            return "x"
        if dy != 0 and (dx == 0 or x % size == 0):
            return "y"
        return "x" if dx != 0 else "y"

    @classmethod
    def next_position(cls, x, y, tx, ty, speed):
        """Advance up to ``speed`` units toward the target.

        Args:
            x: Current x coordinate.
            y: Current y coordinate.
            tx: Target x coordinate.
            ty: Target y coordinate.
            speed: Maximum distance (Manhattan units) to travel.

        Returns:
            Tuple ``(new_x, new_y, distance_moved)``.
        """
        remaining = max(0, int(speed))
        moved = 0
        while remaining > 0:
            axis = cls.choose_axis(x, y, tx, ty)
            if axis is None:
                break
            if axis == "x":
                delta = tx - x
                step = min(remaining, abs(delta))
                x += step if delta > 0 else -step
            else:
                delta = ty - y
                step = min(remaining, abs(delta))
                y += step if delta > 0 else -step
            remaining -= step
            moved += step
        return x, y, moved

    @classmethod
    def plan_route(cls, start, target):
        """Return the list of unit-step points from ``start`` to ``target``.

        The start point is excluded; the target is included.
        """
        x, y = start
        tx, ty = target
        points = []
        while (x, y) != (tx, ty):
            x, y, moved = cls.next_position(x, y, tx, ty, 1)
            if moved == 0:
                break
            points.append((x, y))
        return points

    @classmethod
    def plan_multi_route(cls, start, stops):
        """Return a continuous route visiting ``stops`` in the given order."""
        points = []
        current = start
        for stop in stops:
            points.extend(cls.plan_route(current, stop))
            current = stop
        return points

    @staticmethod
    def nearest_order(start, items, key):
        """Greedily order ``items`` by nearest-next distance from ``start``.

        Args:
            start: Starting ``(x, y)`` point.
            items: Iterable of objects to order.
            key: Function returning the ``(x, y)`` point of an item.

        Returns:
            New list with items in greedy nearest-neighbour order.
        """
        remaining = list(items)
        ordered = []
        x, y = start
        while remaining:
            nxt = min(
                remaining,
                key=lambda item, px=x, py=y: (
                    (key(item)[0] - px) ** 2 + (key(item)[1] - py) ** 2
                ),
            )
            remaining.remove(nxt)
            ordered.append(nxt)
            x, y = key(nxt)
        return ordered
