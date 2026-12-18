"""Grid-based path planning on the 8x8 cell map.

Positions are integer coordinates in the 800x800 space. Each 100x100 cell has
a center point ``(cell_x * 100 + 50, cell_y * 100 + 50)``. Routes are composed
of axis-aligned moves between cell centers, which means riders always travel
along the street lattice formed by the cell centers and make right-angle turns.
"""

import config


class PathPlanner:
    """Computes street-following routes between points on the grid."""

    @staticmethod
    def cell_of(x, y):
        """Return the grid cell index ``(cx, cy)`` containing a coordinate.

        Coordinates equal to the map edge (800) are assigned to the last cell.

        Args:
            x (int): X coordinate.
            y (int): Y coordinate.

        Returns:
            tuple[int, int]: Cell indices in the range 0..GRID_SIZE-1.
        """
        max_index = config.GRID_SIZE - 1
        cx = min(max(x // config.CELL_SIZE, 0), max_index)
        cy = min(max(y // config.CELL_SIZE, 0), max_index)
        return cx, cy

    @staticmethod
    def center_of(cell):
        """Return the center point of a grid cell.

        Args:
            cell (tuple[int, int]): Cell indices ``(cx, cy)``.

        Returns:
            tuple[int, int]: Center coordinates ``(x, y)``.
        """
        half = config.CELL_SIZE // 2
        return (
            cell[0] * config.CELL_SIZE + half,
            cell[1] * config.CELL_SIZE + half,
        )

    @staticmethod
    def _l_path(start, goal, horizontal_first):
        """Build a right-angle path of cells from ``start`` to ``goal``.

        Args:
            start (tuple[int, int]): Start cell.
            goal (tuple[int, int]): Goal cell.
            horizontal_first (bool): Whether to travel along x before y.

        Returns:
            list[tuple[int, int]]: Cells including both endpoints.
        """
        cells = [start]
        x, y = start
        axes = ("x", "y") if horizontal_first else ("y", "x")
        for axis in axes:
            if axis == "x":
                while x != goal[0]:
                    x += 1 if goal[0] > x else -1
                    cells.append((x, y))
            else:
                while y != goal[1]:
                    y += 1 if goal[1] > y else -1
                    cells.append((x, y))
        return cells

    @classmethod
    def route_cells(cls, start, goal, occupied=()):
        """Compute the cell sequence from ``start`` to ``goal``.

        Special cases:
            * Same row or column (rider directly above/below/beside the
              target): a straight line is used.
            * Otherwise two right-angle candidates are evaluated and the one
              that crosses fewer ``occupied`` cells is chosen to reduce path
              conflicts with other riders.

        Args:
            start (tuple[int, int]): Start coordinate ``(x, y)``.
            goal (tuple[int, int]): Goal coordinate ``(x, y)``.
            occupied (iterable): Coordinates occupied by other riders.

        Returns:
            list[tuple[int, int]]: Cell indices including the start cell.
        """
        s = cls.cell_of(*start)
        g = cls.cell_of(*goal)
        if s == g:
            return [s]
        if s[0] == g[0] or s[1] == g[1]:
            # Special case: straight-line movement.
            return cls._l_path(s, g, horizontal_first=(s[1] == g[1]))

        occ = {cls.cell_of(*point) for point in occupied}
        horizontal = cls._l_path(s, g, True)
        vertical = cls._l_path(s, g, False)

        def conflicts(path):
            return sum(1 for cell in path[1:] if cell in occ)

        return vertical if conflicts(vertical) < conflicts(horizontal) else horizontal

    @classmethod
    def plan(cls, start, goal, occupied=()):
        """Return the list of waypoint centers from ``start`` to ``goal``.

        The start cell itself is excluded, so the result can be consumed
        directly as a movement queue.

        Args:
            start (tuple[int, int]): Start coordinate.
            goal (tuple[int, int]): Goal coordinate.
            occupied (iterable): Coordinates occupied by other riders.

        Returns:
            list[tuple[int, int]]: Waypoint cell-center coordinates.
        """
        cells = cls.route_cells(start, goal, occupied)
        return [cls.center_of(cell) for cell in cells[1:]]

    @classmethod
    def full_route(cls, points):
        """Build a continuous cell route through several destinations.

        Args:
            points (list[tuple[int, int]]): Ordered coordinates to visit, for
                example ``[rider_pos, restaurant_pos, customer_pos]``.

        Returns:
            list[tuple[int, int]]: Cell indices forming one continuous route.
        """
        if not points:
            return []
        cells = [cls.cell_of(*points[0])]
        for prev, nxt in zip(points, points[1:]):
            cells.extend(cls.route_cells(prev, nxt)[1:])
        return cells

    @staticmethod
    def segments(cells):
        """Return consecutive cell pairs describing route line segments.

        Args:
            cells (list[tuple[int, int]]): Route cells.

        Returns:
            list[tuple]: Pairs ``(cell_a, cell_b)``.
        """
        return [(cells[i], cells[i + 1]) for i in range(len(cells) - 1)]

    @staticmethod
    def path_length(points, start=None):
        """Return the total Manhattan length in units through ``points``.

        Args:
            points (list[tuple[int, int]]): Coordinates visited in order.
            start (tuple[int, int] | None): Optional starting coordinate.

        Returns:
            int: Total travelled distance in coordinate units.
        """
        total = 0
        current = start
        for point in points:
            if current is not None:
                total += abs(point[0] - current[0]) + abs(point[1] - current[1])
            current = point
        return total
